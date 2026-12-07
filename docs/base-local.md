# Una sola base local

El inicio normal usa `db_agenda.sqlite3` en la raíz del clon principal, compartida por todos sus worktrees. Allí se conserva la base poblada del equipo: cambiar de worktree no cambia los datos ni las cuentas.

## Iniciar con los datos existentes

1. Quite cualquier `DJANGO_DB_NAME` anterior de la terminal.
2. Inicie `manage.py runserver` con el Python de su entorno virtual.
3. Consulte las cuentas en `CREDENCIALES_LOCALES.md`, únicamente en la raíz del clon principal. Ese archivo local está ignorado por Git; no copie contraseñas a documentación versionada.

El arranque no crea usuarios, no restablece contraseñas ni modifica las políticas de autenticación. No ejecute comandos de preparación de datos para reiniciar. La consolidación de bases y entrega de credenciales es una operación local separada; esta configuración no copia ni elimina bases. Git no distribuye los datos ni las credenciales: un clon nuevo necesita provisión local antes de usar este recorrido.

## Resolución y excepciones

- Un clon normal con directorio `.git` usa su propia raíz.
- Un worktree usa su archivo `.git` (`gitdir:`) y el archivo `commondir` para localizar el directorio `.git` principal. Las rutas relativas se resuelven respecto del archivo que las contiene. No se ejecuta Git al iniciar Django.
- Sin marcador `.git` se usa `BASE_DIR`, también en despliegues sin Git.
- Un marcador de worktree malformado o incompleto detiene la configuración con un error claro: no se elige silenciosamente otra base. Repare el marcador o configure una base explícita.

`DJANGO_DB_NAME` sigue disponible para pruebas y despliegues: una ruta relativa se interpreta respecto de `BASE_DIR` del worktree actual, una absoluta se conserva y `:memory:` usa memoria. Un valor vacío se rechaza. La antigua `BASE_DIR/db.sqlite3` sigue protegida. Las pruebas Django usan `:memory:`; no necesitan abrir la base compartida.

Una base explícita es una excepción intencional a la base única. Para volver al valor predeterminado, elimine la variable del proceso, no la defina vacía. Conserve `DJANGO_SECRET_KEY` fuera del repositorio si necesita sesiones persistentes entre reinicios.
