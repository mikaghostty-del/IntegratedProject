"""Ámbitos confiables de ruta; nunca derivados de campos del formulario."""
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from .models import Usuario
from .validadores import Rol

AMBITOS = {"delegados": (Rol.COORDINADOR, Rol.DELEGADO),
           "funcionarios": (Rol.DELEGADO, Rol.FUNCIONARIO)}


def exigir_ambito(actor, ambito):
    if (ambito not in AMBITOS or not actor.is_active
            or actor.rol != AMBITOS[ambito][0]):
        raise PermissionDenied("La cuenta no está autorizada.")
    if ambito == "funcionarios" and (
            not actor.delegacion_id or not actor.delegacion.activa):
        raise PermissionDenied("La delegación debe estar activa para administrar funcionarios.")
    return actor


def actor_vigente(actor, ambito):
    vigente = Usuario.objects.filter(pk=actor.pk).first()
    if vigente is None:
        raise PermissionDenied("La cuenta no está autorizada.")
    return exigir_ambito(vigente, ambito)


def objetivos(actor, ambito):
    exigir_ambito(actor, ambito)
    consulta = Usuario.objects.filter(rol=AMBITOS[ambito][1])
    if ambito == "funcionarios":
        consulta = consulta.filter(delegacion_id=actor.delegacion_id)
    return consulta


def objetivo_en_ambito(actor, ambito, pk):
    return get_object_or_404(objetivos(actor, ambito), pk=pk)
