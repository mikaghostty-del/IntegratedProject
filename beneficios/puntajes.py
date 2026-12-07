"""Historial de la confirmación del punto por inscripción (retirada en T1).

Hasta T4a el Delegado confirmaba el punto de cada beneficio entregado y el
sistema derivaba una ``actividades.Actividad`` por inscripción. El cierre por
asignación (S1-S4, L1-L4) reemplaza ese flujo: el punto se decide al cerrar la
asignación de inscripciones, con una sola actividad por asignación, y vive en
:mod:`beneficios.cierres`.

Aquí no queda servicio de escritura: ``confirmar_puntaje``, ``items_confirmables``
y ``motivo_sin_items`` se retiraron junto con su ruta y su formulario. Se
conserva únicamente la marca de origen de la auditoría histórica, porque
``beneficios.entregas`` la usa para rotular las filas ya registradas sin
presentarlas como un cambio de estado.

Los campos ``Inscripcion.actividad_derivada``, ``punto_confirmado_por`` y
``punto_confirmado_en`` se mantienen como historial de solo lectura: lo ya
confirmado se sigue leyendo y aportando igual que antes, y ninguna inscripción
nueva los escribe.
"""

#: Marca de origen de la auditoría histórica de la confirmación por inscripción.
ORIGEN_AUDITORIA = 'beneficios.confirmacion_puntaje'
