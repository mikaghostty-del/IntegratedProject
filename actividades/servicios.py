"""Casos de uso nuevos sobre el único dominio canónico de actividades."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from cuentas.models import Usuario
from cuentas.validadores import Rol
from .models import Evidencia
from .selectores import funcionarios_asignables, items_asignables


@transaction.atomic
def solicitar_correccion(usuario, pk, *, revision, motivo):
    from django.db.models import Exists, F, OuterRef
    from indicadores.models import Periodo
    from .gestion_solicitudes import identidad
    from .historial import CambioActividad
    from .models import Actividad, CorreccionActividad
    from .senales import registrar

    actor = identidad(usuario)
    if actor.rol != Rol.DELEGADO:
        raise PermissionDenied
    from django.shortcuts import get_object_or_404
    actividad = get_object_or_404(Actividad.objects.select_related('funcionario', 'evidencia'),
                                  pk=pk, funcionario__delegacion_id=actor.delegacion_id)
    if not motivo.strip():
        raise ValidationError('El motivo es obligatorio.')
    periodo = Periodo.objects.select_for_update().filter(
        abierto=True, fecha_inicio__lte=actividad.fecha, fecha_fin__gte=actividad.fecha).first()
    if not periodo:
        raise ValidationError('El período de esta actividad está cerrado.')
    activas = CorreccionActividad.objects.filter(actividad_id=OuterRef('pk'), estado__in=CorreccionActividad.ESTADOS_ACTIVOS)
    if not Actividad.objects.filter(pk=pk, revision_puntaje=revision,
            evidencia__estado=Evidencia.Estado.APROBADA).alias(
            _activa=Exists(activas)).filter(_activa=False).update(
            revision_puntaje=F('revision_puntaje') + 1, puntuar=None,
            tipo_confirmado='', beneficiario_confirmado=''):
        raise ValidationError('La actividad cambió o no admite una corrección. Recargue antes de reintentar.')
    actividad.refresh_from_db()
    campos = ('descripcion', 'accion', 'contacto', 'telefono', 'tipo_declarado', 'beneficiario_declarado')
    correccion = CorreccionActividad.objects.create(
        actividad=actividad, actor=actor, motivo=motivo.strip(),
        datos_originales={campo: getattr(actividad, campo) for campo in campos},
        foto_original=actividad.evidencia.archivo.name)
    registrar(actividad, CambioActividad.Accion.SOLICITUD_CORRECCION, actor,
              {'motivo': correccion.motivo, 'correccion_id': correccion.pk})
    return correccion


def reenviar_correccion(usuario, pk, *, revision, datos, foto=None):
    from django.core.files.storage import default_storage
    from django.db.models import F
    from django.shortcuts import get_object_or_404
    from indicadores.models import Periodo
    from .gestion_solicitudes import identidad
    from .historial import CambioActividad
    from .models import Actividad, CorreccionActividad, VersionCorreccion
    from .senales import CAMPOS_SEGUIDOS, _legible, registrar
    from .vinculos_comunales import sincronizar_vinculo

    actor = identidad(usuario)
    if actor.rol != Rol.FUNCIONARIO:
        raise PermissionDenied
    guardado = None
    try:
        with transaction.atomic():
            actividad = get_object_or_404(Actividad.objects.select_related('evidencia'), pk=pk, funcionario=actor)
            periodo = Periodo.objects.select_for_update().filter(abierto=True,
                fecha_inicio__lte=actividad.fecha, fecha_fin__gte=actividad.fecha).first()
            if not periodo:
                raise ValidationError('El período de esta actividad está cerrado.')
            correccion = CorreccionActividad.objects.filter(actividad=actividad, estado='solicitada').first()
            if not correccion:
                raise ValidationError('La corrección cambió. Recargue antes de reintentar.')
            # Los campos declarados de tipo/beneficiario ya no se capturan (S3/T3);
            # si un registro histórico los tenía, quedan intactos.
            campos = ('descripcion', 'accion', 'contacto', 'telefono')
            antes = {campo: getattr(actividad, campo) for campo in campos}
            nombre_vinculo_antes = actividad.organizacion_nombre
            for campo in campos:
                setattr(actividad, campo, datos[campo])
            # El POST antiguo sin ids conserva el vínculo guardado; los ids que
            # viajan se validan con el alcance del catálogo y solo un cambio de
            # organización actualiza la instantánea congelada (T2, S1-S2).
            cambio_vinculo = sincronizar_vinculo(actividad, actor.delegacion_id, datos)
            actividad.full_clean()
            evidencia = actividad.evidencia
            if foto:
                evidencia.archivo = foto
                evidencia.full_clean()
            if not Actividad.objects.filter(pk=pk, revision_puntaje=revision,
                    correcciones__pk=correccion.pk, correcciones__estado='solicitada').update(
                    revision_puntaje=F('revision_puntaje') + 1):
                raise ValidationError('La corrección cambió. Recargue antes de reintentar.')
            if foto:
                nombre = evidencia._meta.get_field('archivo').generate_filename(evidencia, foto.name)
                guardado = default_storage.save(nombre, foto)
            ruta = guardado or evidencia.archivo.name
            version = VersionCorreccion.objects.create(correccion=correccion, actor=actor, foto=ruta)
            escritura = {campo: getattr(actividad, campo) for campo in campos}
            if cambio_vinculo:
                escritura.update(organizacion=actividad.organizacion,
                                 contacto_persona=actividad.contacto_persona,
                                 organizacion_nombre=actividad.organizacion_nombre)
            Actividad.objects.filter(pk=pk).update(**escritura)
            Evidencia.objects.filter(pk=evidencia.pk).update(archivo=ruta, estado=Evidencia.Estado.PENDIENTE,
                validador=None, validada_en=None, observacion='')
            correccion.estado = 'enviada'
            correccion.save(update_fields=['estado'])
            cambios = {CAMPOS_SEGUIDOS[c]: {'antes': _legible(c, antes[c]), 'despues': _legible(c, getattr(actividad, c))}
                       for c in campos if antes[c] != getattr(actividad, c)}
            detalle = {'campos': cambios, 'motivo': correccion.motivo, 'version_id': version.pk}
            if cambio_vinculo:
                detalle['vinculo'] = {'antes': nombre_vinculo_antes or None,
                                      'despues': actividad.organizacion_nombre or None}
            registrar(actividad, CambioActividad.Accion.EVIDENCIA_CORREGIDA, actor, detalle)
    except Exception:
        if guardado:
            default_storage.delete(guardado)
        raise
    return correccion


@transaction.atomic
def asignar_actividad(delegado, actividad):
    # No confiar en instancias de identidad ni catálogos retenidas por el cliente.
    delegado = Usuario.objects.get(pk=delegado.pk)
    if not delegado.is_active or delegado.rol != Rol.DELEGADO:
        raise PermissionDenied("Solo un Delegado activo puede asignar actividades.")
    funcionario = funcionarios_asignables(delegado).filter(pk=actividad.funcionario_id).first()
    if funcionario is None:
        raise ValidationError("El destinatario debe ser un Funcionario activo de su delegación.")
    item = items_asignables(delegado).filter(pk=actividad.item_id).first()
    if item is None:
        raise ValidationError("El ítem debe estar activo y pertenecer a su delegación.")
    actividad.funcionario = funcionario
    actividad.item = item
    actividad.asignada_por = delegado
    from .calendario import validar_carga_original
    from .cupos import admitir
    # Coerción de fecha y validación canónicas antes de comparar o reclamar cupo.
    actividad.full_clean()
    validar_carga_original(actividad.fecha)
    with admitir(funcionario.pk):
        actividad.save()  # Compatibilidad de cargo, período y código: contrato existente.
        return actividad


@transaction.atomic
def entregar_evidencia(funcionario, actividad, archivo, *, tipo_declarado=None, beneficiario_declarado=None,
                       organizacion_id=None, contacto_persona_id=None):
    from .vinculos_comunales import sincronizar_vinculo

    funcionario = Usuario.objects.get(pk=funcionario.pk)
    if (not funcionario.is_active or funcionario.rol != Rol.FUNCIONARIO
            or funcionario.pk != actividad.funcionario_id):
        raise PermissionDenied("Solo el dueño activo puede entregar la evidencia.")
    if Evidencia.objects.filter(actividad=actividad).exists():
        raise ValidationError("Esta actividad no admite una entrega inicial.")
    evidencia = Evidencia(actividad=actividad, archivo=archivo)
    evidencia._verificar_periodo_abierto()
    # El POST antiguo sin ids conserva el vínculo guardado; los ids que viajan
    # se validan con el alcance del catálogo a la delegación del dueño y un
    # cambio de organización actualiza la instantánea congelada (T2, S1-S2).
    cambio_vinculo = sincronizar_vinculo(actividad, funcionario.delegacion_id, {
        "organizacion_id": organizacion_id, "contacto_persona_id": contacto_persona_id})
    if tipo_declarado is not None and beneficiario_declarado is not None:
        actividad.tipo_declarado = tipo_declarado
        actividad.beneficiario_declarado = beneficiario_declarado
        actividad._actor_cambio = funcionario
        actividad.save(update_fields=['tipo_declarado', 'beneficiario_declarado'])
    if cambio_vinculo:
        actividad.save(update_fields=['organizacion', 'contacto_persona', 'organizacion_nombre'])
    evidencia.save()  # Incluye validación canónica de imágenes; siempre pendiente.
    return evidencia
