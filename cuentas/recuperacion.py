"""Recuperación con las vistas y tokens de Django y revocación propia de SGR."""
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.contrib.auth.views import (
    INTERNAL_RESET_SESSION_TOKEN, PasswordResetConfirmView, PasswordResetView,
)
from django.core.exceptions import ValidationError
from django.db import OperationalError, connection, transaction
from django.shortcuts import redirect
from django.db.models import F
from django.urls import reverse_lazy
from django.utils import translation

from .models import Usuario


class TokenRecuperacion(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        return f"{super()._make_hash_value(user, timestamp)}:{user.is_active}:{user.version_sesion}"


token_recuperacion = TokenRecuperacion()


class FormularioRecuperacion(PasswordResetForm):
    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class IdiomaRecuperacion:
    def dispatch(self, request, *args, **kwargs):
        with translation.override("es"):
            respuesta = super().dispatch(request, *args, **kwargs)
            # TemplateResponse difiere las traducciones lazy hasta renderizar.
            if hasattr(respuesta, "render"):
                respuesta.render()
            return respuesta


class SolicitarRecuperacion(IdiomaRecuperacion, PasswordResetView):
    form_class = FormularioRecuperacion
    template_name = "cuentas/recuperar_password.html"
    email_template_name = "cuentas/recuperacion_email.txt"
    subject_template_name = "cuentas/recuperacion_asunto.txt"
    success_url = reverse_lazy("cuentas:recuperacion_enviada")
    token_generator = token_recuperacion


class ConfirmarRecuperacion(IdiomaRecuperacion, PasswordResetConfirmView):
    template_name = "cuentas/recuperacion_confirmar.html"
    success_url = reverse_lazy("cuentas:recuperacion_completa")
    token_generator = token_recuperacion

    def get_user(self, uidb64):
        usuario = super().get_user(uidb64)
        return usuario if usuario and usuario.is_active and usuario.has_usable_password() else None

    def form_valid(self, form):
        # Revalidar el enlace bajo protección de escritura, no solo al abrirlo.
        try:
            with transaction.atomic():
                if connection.vendor == "sqlite":
                    Usuario.objects.filter(pk=self.user.pk).update(password=F("password"))
                    consulta = Usuario.objects
                elif connection.features.has_select_for_update:
                    consulta = Usuario.objects.select_for_update()
                else:
                    raise OperationalError("La base no admite la protección requerida.")
                vigente = consulta.filter(pk=self.user.pk).first()
                token = self.request.session.get(INTERNAL_RESET_SESSION_TOKEN)
                if not vigente or not vigente.is_active or not vigente.has_usable_password() or not self.token_generator.check_token(vigente, token):
                    form.add_error(None, "El enlace ya no es válido. Solicite uno nuevo.")
                    return self.form_invalid(form)
                validate_password(form.cleaned_data["new_password1"], vigente)
                vigente.set_password(form.cleaned_data["new_password1"])
                vigente.contrasena_temporal = False
                vigente.save(update_fields=["password", "contrasena_temporal"])
        except ValidationError:
            form.add_error(None, "La cuenta cambió. Solicite un enlace nuevo.")
            return self.render_to_response(self.get_context_data(form=form), status=409)
        except OperationalError as error:
            if not any(marca in str(error).lower() for marca in ("locked", "deadlock", "serialization")):
                raise
            form.add_error(None, "La cuenta está siendo modificada. Vuelva a intentarlo.")
            return self.render_to_response(self.get_context_data(form=form), status=409)
        del self.request.session[INTERNAL_RESET_SESSION_TOKEN]
        return redirect(self.success_url)
