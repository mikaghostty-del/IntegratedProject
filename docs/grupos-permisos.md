# Grupos fijos por perfil

El rol persistido determina el grupo `Perfil: <rol>`. Al crear una cuenta o cambiar su rol se sincroniza ese grupo en la misma transacción; los grupos ajenos se conservan y no conceden acceso al producto. Un guardado parcial que no incluye el rol no cambia la pertenencia. La migración crea las capacidades y asigna el grupo a las cuentas existentes.

El formulario de Usuarios distingue el grupo y las capacidades efectivas persistidas de la cuenta existente de la referencia de perfiles previstos para crear o cambiar de rol. Una cuenta inactiva no muestra capacidades efectivas. No permite seleccionar grupos ni permisos individuales. El middleware verifica en cada ruta de negocio la pertenencia al grupo correspondiente y la capacidad de ese grupo, sin usar `has_perm` ni privilegios de superusuario. Si falta la pertenencia o capacidad, se rechaza la solicitud; la comprobación no repara el grupo. El inicio de sesión, recuperación, salida y cuenta propia permanecen disponibles.

Las capacidades son una barrera adicional, no sustituyen las restricciones existentes de delegación, propiedad, estado o período. Las funciones de servicio llamadas directamente fuera de HTTP mantienen sus guardas de dominio y no pasan por el middleware.
