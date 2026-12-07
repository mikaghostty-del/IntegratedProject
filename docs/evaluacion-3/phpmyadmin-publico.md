# phpMyAdmin público: preparación y acceso

Acceso operativo: **<https://54.83.57.24/phpmyadmin/>**.
Publicación aplicada y comprobada por HTTP real; ver [evidencias](evidencias/phpmyadmin-publico-54.83.57.24.md).
No hay filtro de IP en Nginx: la entrada tiene autenticación HTTP Basic y luego
login SQL por cookie. El usuario
Basic `sgr_panel` es distinto del usuario SQL `sgr_viewer`, limitado a lectura.
No compartir el archivo PEM, credenciales root ni usar escritura.

## Entrar y compartir con un colega

1. Abrir la URL HTTPS, sin túnel SSH.
2. En el primer diálogo del navegador, usar `sgr_panel` y el valor de
   `PANEL_PASSWORD` del archivo privado indicado más abajo.
3. En el formulario phpMyAdmin, usar `sgr_viewer` y el valor de `MYSQL_PASSWORD`
   del archivo del lector. No son las credenciales de SGR ni de Gmail.
4. Elegir `sgr`. Solo consulta: las tablas pueden contener datos sensibles.

Compartir URL y ambas credenciales únicamente con colegas autorizados mediante
un canal privado. No compartir el PEM. La apertura y entrada visual en el
navegador las realiza cada operador; la verificación registrada fue HTTP real.

## Procedimiento de instalación ya realizado

**No repetir en esta instancia:** el apply ya se ejecutó correctamente.
El operador debe revisar y transferir el helper verificado sin incluir secretos.
Los siguientes comandos documentan la única ejecución, no una actualización:

```sh
sudo bash publish_phpmyadmin.sh --plan 54.83.57.24
sudo bash publish_phpmyadmin.sh --render-config 54.83.57.24
sudo bash publish_phpmyadmin.sh 54.83.57.24
```

`--render-config` muestra las ubicaciones Nginx y la política PHP, sin secretos
ni cambios. El apply conserva el contenedor anterior detenido y renombrado, y
una copia del Nginx anterior. Ante un fallo intenta restaurar ambos; verificar
los servicios y diagnosticar antes de cualquier recuperación manual o reintento.
Los artefactos existentes impiden repetir el procedimiento a ciegas. No modifica
la base ni sus permisos, ni publica su puerto.

Solo en una sesión privada del operador, consultar con
`sudo less /etc/sgr/phpmyadmin-panel.env` la credencial Basic y con
`sudo less /etc/sgr/phpmyadmin-reader.env` la credencial SQL. Entregarlas por
un canal seguro autorizado, no en chat, capturas ni registros. Abrir la URL,
introducir primero `sgr_panel` y después `sgr_viewer`; verificar tablas y que
una escritura sea rechazada, sin usar root. Se comprobaron externamente TLS y
los rechazos 401, y contra el proxy HTTPS local ambas autenticaciones, assets y
estructura; SQL rechazó escritura con 1142 y mantuvo el contador de migraciones.
No se afirma una nueva captura autenticada de navegador ni rollback real.
