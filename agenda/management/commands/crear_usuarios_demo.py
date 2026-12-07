"""
Crea una base de demostración con usuarios de cada rol para recorrer las pantallas de la agenda.

  * 6 delegaciones, 9 cargos y el período trimestral vigente (abierto).
  * Pauta de cada cargo en cada delegación (6 ítems con ponderadores que suman 100).
  * 1 Administrador, 1 Coordinador, 1 Delegado por delegación y 6 Funcionarios
    por cargo en cada delegación (datos ficticios, correos @sgr.demo).
  * Asignación individual de cada Funcionario: los mismos ítems, cantidades y pesos de
    la pauta de su cargo, sin repartir la cantidad del cargo entre compañeros.
  * Actividades de ejemplo con evidencias aprobadas, pendientes y rechazadas, actividades
    asignadas por el Delegado que aún no se entregan, y su historial de cambios.

Todas las cuentas usan la misma contraseña de demostración (se imprime al final).
No es para producción. Se niega a correr sobre la base canónica del equipo o sobre una
base que ya contenga datos personales ajenos, incluidas asignaciones de metas.

Uso:  python manage.py crear_usuarios_demo [--limpiar] [--por-cargo N]
"""
import random
import re
import secrets
from pathlib import Path
import struct
import unicodedata
import zlib
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.utils import timezone
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from cuentas.validadores import Rol
from indicadores.models import AsignacionMetaFuncionario, Item, MetaItem, Periodo
from organizacion.models import Cargo, Delegacion
from actividades.historial import CambioActividad
from actividades.models import Actividad, Evidencia, Validacion

DOMINIO = "sgr.demo"

DELEGACIONES = ["Avenida del Mar", "Centro", "La Antena", "Las Compañías", "La Pampa", "Rural"]
JEFES = ["Carlos Reyes", "Lucía Vega", "Diego Herrera", "Patricia Núñez", "Roberto Silva", "Sandra Castro"]

# [peso, meta individual] por ítem; el objetivo del cargo es meta × 6.
ITEMS = [
    "Atención de usuario teléfono y presencial", "Visitas a reuniones con organizaciones",
    "Conformación de directivas definitiva", "Gestión de talleres y actividades",
    "Emergencia", "Soluciones al ingreso al tubo",
]
PAUTAS = {
    "Rural": [[15, 30], [30, 14], [10, 4], [20, 8], [15, 4], [10, 8]],
    "T OC": [[30, 50], [10, 8], [5, 2], [10, 4], [5, 2], [40, 20]],
    "G. Social": [[20, 36], [15, 10], [10, 4], [35, 12], [15, 5], [5, 6]],
    "AP ADM.": [[35, 60], [5, 4], [5, 2], [10, 6], [5, 2], [40, 25]],
    "Sup Diseño": [[10, 20], [25, 12], [30, 8], [15, 6], [10, 3], [10, 8]],
    "Coor Diseño": [[10, 20], [20, 10], [35, 10], [20, 8], [5, 2], [10, 8]],
    "Proy Com": [[10, 24], [20, 10], [15, 5], [40, 10], [5, 2], [10, 6]],
    "Plan y Con": [[20, 40], [35, 14], [10, 4], [15, 6], [10, 3], [10, 10]],
    "Gestor y Seguridad": [[20, 36], [15, 10], [5, 2], [10, 6], [35, 5], [15, 10]],
}
NOMBRES = ["Mario", "Rosa", "Felipe", "Valentina", "Camila", "Matías", "Daniela", "Héctor", "Javier", "Patricio",
           "Carolina", "Andrés", "Francisca", "Sebastián", "Paula", "Rodrigo", "Marcela", "Cristián", "Ignacio", "Constanza"]
APELLIDOS = ["Soto", "Campos", "Díaz", "Muñoz", "Rojas", "Olivares", "Araya", "Pizarro", "Cortés", "Tapia", "Vera",
             "Salinas", "Godoy", "Carvajal", "Rivera", "Núñez", "Aguirre", "Pinto", "Herrera", "Flores"]
TITULOS = ["Atención en terreno", "Reunión con junta de vecinos", "Gestión de solicitud ciudadana",
           "Coordinación con unidad municipal", "Levantamiento de necesidades", "Apoyo a organización comunitaria"]


def _png_demo():
    """PNG de 16x16 (gris) construido a mano: no requiere Pillow para crearlo."""
    def trozo(tipo, datos):
        cuerpo = tipo + datos
        return struct.pack(">I", len(datos)) + cuerpo + struct.pack(">I", zlib.crc32(cuerpo) & 0xFFFFFFFF)

    filas = b"".join(b"\x00" + b"\xb0\xb4\xbb" * 16 for _ in range(16))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b""))


def _slug(texto):
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", ".", texto.lower()).strip(".")


class Command(BaseCommand):
    help = "Crea usuarios de demostración de cada rol, con delegaciones, cargos, pautas, " \
           "asignaciones individuales y actividades de ejemplo."

    def add_arguments(self, parser):
        parser.add_argument("--limpiar", action="store_true", help="Borra antes los datos de demostración.")
        parser.add_argument("--forzar", action="store_true", help="Opción compatible: no omite ninguna protección de datos ni de desarrollo.")
        parser.add_argument("--por-cargo", type=int, default=6, help="Funcionarios por cargo y delegación (6 por defecto).")

    def _base_protegida(self):
        nombre = str(settings.DATABASES["default"]["NAME"])
        seleccionada = Path(nombre)
        if seleccionada.name.lower() == "db_equipo_demo.sqlite3":
            return True
        if nombre == ":memory:":
            return False
        base = Path(settings.BASE_DIR)
        if not seleccionada.is_absolute():
            seleccionada = base / seleccionada
        canonica = base / "db_equipo_demo.sqlite3"
        try:
            if seleccionada.resolve() == canonica.resolve():
                return True
            return seleccionada.exists() and canonica.exists() and seleccionada.samefile(canonica)
        except OSError:
            # Si no se puede comprobar la identidad, no autorizar escrituras.
            return True

    def _items_demo(self):
        return Item.objects.filter(nombre__in=ITEMS, cargo__nombre__in=PAUTAS,
                                   delegacion__nombre__in=DELEGACIONES)

    def _verificar_datos(self):
        User = get_user_model()
        usuarios = User.objects.filter(email__endswith=f"@{DOMINIO}")
        items = self._items_demo()
        actividades = Actividad.objects.filter(funcionario__in=usuarios, item__in=items)
        # Los nombres reservados solo se reconocen en una demo ya creada; una base
        # sin cuentas demo no puede aportar catálogos ni períodos que adoptar.
        hay_demo = usuarios.filter(email=f"administrador@{DOMINIO}").exists()
        hay_catalogos = any(m.objects.exists() for m in (Delegacion, Cargo, Periodo, Item, MetaItem))
        # El comando solo escribe asignaciones de sus propios Funcionarios demo, sobre sus
        # ítems demo y el período abierto que usa para la semilla. Cualquier otra fila
        # personal es dato ajeno: no se crea ni se borra.
        abierto = Periodo.objects.filter(abierto=True).first()
        propias = AsignacionMetaFuncionario.objects.filter(
            funcionario__in=usuarios, item__in=items, periodo=abierto)
        ajenos = (
            User.objects.exclude(pk__in=usuarios).exists()
            or (not hay_demo and hay_catalogos)
            or Delegacion.objects.exclude(nombre__in=DELEGACIONES).exists()
            or Cargo.objects.exclude(nombre__in=PAUTAS).exists()
            or Item.objects.exclude(pk__in=items).exists()
            or MetaItem.objects.exclude(item__in=items).exists()
            or AsignacionMetaFuncionario.objects.exclude(pk__in=propias).exists()
            or Actividad.objects.exclude(pk__in=actividades).exists()
            or Evidencia.objects.exclude(actividad__in=actividades).exists()
            or Validacion.objects.exclude(evidencia__actividad__in=actividades).exists()
            or CambioActividad.objects.exclude(actividad__in=actividades).exists()
        )
        # El comando crea únicamente trimestres calendario usados por sus pautas.
        for periodo in Periodo.objects.all():
            trimestre = (periodo.fecha_inicio.month - 1) // 3 + 1
            siguiente = (date(periodo.fecha_inicio.year + 1, 1, 1) if trimestre == 4
                         else date(periodo.fecha_inicio.year, trimestre * 3 + 1, 1))
            if (periodo.nombre != f"Q{trimestre} {periodo.fecha_inicio.year}"
                    or periodo.fecha_inicio != date(periodo.fecha_inicio.year, trimestre * 3 - 2, 1)
                    or periodo.fecha_fin != siguiente - timedelta(days=1)
                    or not MetaItem.objects.filter(item__in=items, periodo=periodo).exists()):
                ajenos = True
        if ajenos:
            raise CommandError("La base contiene datos ajenos a la demostración. Use una base vacía exclusiva.")

    def _limpiar(self):
        items = self._items_demo()
        actividades = Actividad.objects.filter(funcionario__email__endswith=f"@{DOMINIO}", item__in=items)
        CambioActividad.objects.filter(actividad__in=actividades).delete()
        Validacion.objects.filter(evidencia__actividad__in=actividades).delete()
        Evidencia.objects.filter(actividad__in=actividades).delete()
        actividades.delete()
        # Primero las metas personales: la asignación referencia con PROTECT al ítem
        # y al funcionario que se eliminan justo después.
        AsignacionMetaFuncionario.objects.filter(
            funcionario__email__endswith=f"@{DOMINIO}").delete()
        MetaItem.objects.filter(item__in=items).delete()
        items.delete()
        User = get_user_model()
        for u in User.objects.filter(email__endswith=f"@{DOMINIO}"):
            u.delete()
        self.stdout.write("Datos de demostración anteriores eliminados.")

    @transaction.atomic
    def handle(self, *args, **opciones):
        if not settings.DEBUG:
            raise CommandError("Solo se permite crear datos de demostración con DEBUG=True.")
        if opciones["por_cargo"] <= 0:
            raise CommandError("--por-cargo debe ser un entero mayor que cero.")
        if self._base_protegida():
            raise CommandError(
                "Esta es la base canónica del equipo (db_equipo_demo.sqlite3). Use una base propia: "
                "defina DJANGO_DB_NAME con otro nombre."
            )
        self._verificar_datos()
        User = get_user_model()
        if opciones["limpiar"]:
            self._limpiar()
        elif User.objects.filter(email=f"administrador@{DOMINIO}").exists():
            self.stdout.write(self.style.WARNING("Ya hay datos de demostración. Use --limpiar para reiniciarlos."))
            return

        rng = random.Random(2026)
        hoy = date.today()
        clave = secrets.token_urlsafe(32)
        clave_hash = make_password(clave)

        # ---- catálogos
        delegaciones = {n: Delegacion.objects.get_or_create(nombre=n)[0] for n in DELEGACIONES}
        cargos = {n: Cargo.objects.get_or_create(nombre=n)[0] for n in PAUTAS}

        # ---- período abierto: el trimestre que contiene hoy
        periodo = Periodo.objects.filter(abierto=True).first()
        if periodo is None:
            trimestre = (hoy.month - 1) // 3
            inicio = date(hoy.year, trimestre * 3 + 1, 1)
            fin_mes = trimestre * 3 + 3
            fin = (date(hoy.year + 1, 1, 1) if fin_mes == 12 else date(hoy.year, fin_mes + 1, 1)) - timedelta(days=1)
            periodo = Periodo(nombre=f"Q{trimestre + 1} {hoy.year}", fecha_inicio=inicio, fecha_fin=fin, abierto=True)
            periodo.full_clean()
            periodo.save()

        def crear(email, nombre, rol, delegacion=None, cargo=None):
            partes = nombre.split()
            u = User(email=email, first_name=partes[0], last_name=" ".join(partes[1:]), rol=rol,
                     delegacion=delegacion, cargo=cargo, password=clave_hash,
                     is_staff=False, is_superuser=False)
            u.save()
            return u

        # ---- cuentas de gestión
        credenciales = []
        admin = crear(f"administrador@{DOMINIO}", "Pedro González", Rol.ADMINISTRADOR)
        coord = crear(f"coordinador@{DOMINIO}", "Ana Morales", Rol.COORDINADOR)
        credenciales += [(Rol.ADMINISTRADOR, "—", admin.email), (Rol.COORDINADOR, "—", coord.email)]
        delegados = {}
        for nombre, jefe in zip(DELEGACIONES, JEFES):
            d = crear(f"delegado.{_slug(nombre)}@{DOMINIO}", jefe, Rol.DELEGADO, delegaciones[nombre])
            delegados[nombre] = d
            credenciales.append((Rol.DELEGADO, nombre, d.email))

        # ---- pautas, ítems y funcionarios
        funcionarios, usados, n = [], set(), 0
        metas_por_cargo = {}
        pautas_personales = {}
        for nombre_del, delegacion in delegaciones.items():
            for nombre_cargo, filas in PAUTAS.items():
                for nombre_item, (peso, meta) in zip(ITEMS, filas):
                    item = Item.objects.create(nombre=nombre_item, cargo=cargos[nombre_cargo], delegacion=delegacion)
                    MetaItem.objects.create(item=item, periodo=periodo, objetivo=meta * opciones['por_cargo'], peso=peso)
                    metas_por_cargo.setdefault((nombre_del, nombre_cargo), []).append((item, meta))
                    pautas_personales.setdefault((nombre_del, nombre_cargo), []).append((item, peso, meta))
                for k in range(opciones['por_cargo']):
                    n += 1
                    while True:
                        nombre = f"{NOMBRES[rng.randrange(20)]} {APELLIDOS[rng.randrange(20)]} {APELLIDOS[rng.randrange(20)]}"
                        if nombre not in usados:
                            usados.add(nombre)
                            break
                    if k == 0 and nombre_cargo == "Rural":
                        correo = f"funcionario.{_slug(nombre_del)}@{DOMINIO}"  # acceso fácil de recordar
                        credenciales.append((Rol.FUNCIONARIO, f"{nombre_del} · {nombre_cargo}", correo))
                    else:
                        correo = f"{_slug(nombre)}.{n:03d}@{DOMINIO}"
                    funcionarios.append(crear(correo, nombre, Rol.FUNCIONARIO, delegacion, cargos[nombre_cargo]))

        # ---- asignaciones personales: la misma plantilla ítem/cantidad/peso del cargo,
        # copiada tal cual a cada Funcionario (S1, S2, S3 y S7), después de crear las cuentas.
        asignaciones = []
        for persona in funcionarios:
            filas_personales = pautas_personales[(persona.delegacion.nombre, persona.cargo.nombre)]
            asignaciones.extend(
                AsignacionMetaFuncionario(funcionario=persona, item=item, periodo=periodo,
                                          objetivo=meta, peso=peso)
                for item, peso, meta in filas_personales)
        AsignacionMetaFuncionario.objects.bulk_create(asignaciones, batch_size=500)
        # Misma validación que la copia inicial canónica (peso 1-100 y suma ≤ 100 % por
        # funcionario), ahora que el estado final está guardado: una fila leída por
        # funcionario comprueba el presupuesto completo de esa persona, y todas las
        # personas de un cargo reciben los mismos ítems y pesos.
        representantes = {}
        for asignacion in asignaciones:
            representantes.setdefault(asignacion.funcionario_id, asignacion)
        for asignacion in representantes.values():
            AsignacionMetaFuncionario.objects.get(
                funcionario_id=asignacion.funcionario_id, item_id=asignacion.item_id,
                periodo_id=asignacion.periodo_id).full_clean()

        # ---- actividades de ejemplo (modelos canónicos; sin validar fila por fila, solo para la demostración)
        destino = Path(settings.MEDIA_ROOT) / "evidencias"
        destino.mkdir(parents=True, exist_ok=True)
        # Creación exclusiva: jamás sobrescribir un archivo, ni siquiera en un reset.
        while True:
            nombre_archivo = f"demo_{secrets.token_hex(16)}.png"
            try:
                with (destino / nombre_archivo).open("xb") as archivo:
                    archivo.write(_png_demo())
                break
            except FileExistsError:
                continue

        dias = max(1, (min(hoy, periodo.fecha_fin) - periodo.fecha_inicio).days)
        filas, tipos = [], []
        for u in funcionarios:
            tasa = rng.choice([0.25, 0.4, 0.55, 0.7, 0.85, 0.95, 1.0])
            items = metas_por_cargo[(u.delegacion.nombre, u.cargo.nombre)]
            delegado = delegados[u.delegacion.nombre]

            def nueva(tipo, item, tubo=False):
                filas.append(Actividad(
                    funcionario=u, item=item, fecha=periodo.fecha_inicio + timedelta(days=rng.randrange(dias + 1)),
                    descripcion=f"{rng.choice(TITULOS)} #{len(filas) + 1}", accion="Acción registrada en terreno",
                    contacto="Contacto demo", telefono="+56912345678", ingresa_agenda=tubo,
                    codigo=f"TMP-{len(filas) + 1:07d}",
                    asignada_por=delegado if tipo == "asignada" else None,
                ))
                tipos.append(tipo)

            for item, meta in items:
                for _ in range(max(0, round(meta * tasa))):
                    nueva("aprobada", item, tubo=rng.random() < 0.3)
            for _ in range(rng.randrange(0, 3)):
                nueva("asignada", rng.choice(items)[0], tubo=rng.random() < 0.4)
            if rng.random() < 0.3:
                nueva("pendiente", rng.choice(items)[0], tubo=rng.random() < 0.4)
            if rng.random() < 0.12:
                nueva("rechazada", rng.choice(items)[0])
        Actividad.objects.bulk_create(filas, batch_size=500)

        # El código canónico usa el id (ACT-AAAA-NNNNNN): se fija ahora que existen los ids.
        ids = {}
        creadas = list(Actividad.objects.filter(codigo__startswith="TMP-").order_by("codigo"))
        for a, fila in zip(creadas, filas):
            a.codigo = f"ACT-{a.fecha.year}-{a.pk:06d}"
            ids[fila.codigo] = a.pk
        Actividad.objects.bulk_update(creadas, ["codigo"], batch_size=500)

        ahora = timezone.now()
        evidencias = []
        for a, tipo in zip(filas, tipos):
            if tipo == "asignada":
                continue  # asignada por el Delegado, aún sin entrega
            delegado = delegados[a.funcionario.delegacion.nombre]
            evidencias.append(Evidencia(
                actividad_id=ids[a.codigo], archivo=f"evidencias/{nombre_archivo}", estado=tipo,
                observacion="Foto borrosa: vuelve a subirla" if tipo == "rechazada" else "",
                validador_id=None if tipo == "pendiente" else delegado.pk,
                validada_en=ahora if tipo == "aprobada" else None,
            ))
        Evidencia.objects.bulk_create(evidencias, batch_size=500)
        id_evidencia = {a_id: pk for a_id, pk in Evidencia.objects.values_list("actividad_id", "pk")}

        validaciones, cambios = [], []
        Accion = CambioActividad.Accion
        for a, tipo in zip(filas, tipos):
            pk = ids[a.codigo]
            delegado = delegados[a.funcionario.delegacion.nombre]
            if tipo == "asignada":
                cambios.append(CambioActividad(actividad_id=pk, usuario_id=delegado.pk, accion=Accion.ASIGNADA,
                    detalle={"funcionario": a.funcionario.get_full_name(), "item": str(a.item), "fecha": a.fecha.isoformat()}))
                continue
            cambios.append(CambioActividad(actividad_id=pk, usuario_id=a.funcionario.pk, accion=Accion.REGISTRADA,
                detalle={"item": str(a.item), "fecha": a.fecha.isoformat()}))
            cambios.append(CambioActividad(actividad_id=pk, usuario_id=a.funcionario.pk,
                accion=Accion.EVIDENCIA_ENTREGADA, detalle={"entrega_posterior": False}))
            if tipo in ("aprobada", "rechazada"):
                observacion = "Foto borrosa: vuelve a subirla" if tipo == "rechazada" else ""
                validaciones.append(Validacion(evidencia_id=id_evidencia[pk], verificador_id=delegado.pk,
                                               resultado=tipo, observacion=observacion))
                cambios.append(CambioActividad(actividad_id=pk, usuario_id=delegado.pk,
                    accion=Accion.APROBADA if tipo == "aprobada" else Accion.RECHAZADA,
                    detalle={"observacion": observacion}))
        Validacion.objects.bulk_create(validaciones, batch_size=500)
        CambioActividad.objects.bulk_create(cambios, batch_size=500)

        self.stdout.write(self.style.SUCCESS(
            f"Listo: {len(delegaciones)} delegaciones, {len(cargos)} cargos, {len(funcionarios)} funcionarios y "
            f"{len(filas)} actividades y {len(cambios)} cambios en su historial. Período abierto: {periodo.nombre}."
        ))
        self.stdout.write(f"\nCONTRASEÑA DE TODAS LAS CUENTAS: {clave}\n")
        self.stdout.write(f"{'Rol':<14}{'Delegación / cargo':<32}Correo")
        for rol, donde, correo in credenciales:
            self.stdout.write(f"{rol:<14}{donde:<32}{correo}")
        self.stdout.write("\nEl resto de los funcionarios usa correos <nombre>.<apellidos>.<n>@sgr.demo (ver Usuarios).")
