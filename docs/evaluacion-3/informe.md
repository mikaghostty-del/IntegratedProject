# Informe Técnico — Evaluación Sumativa #3: Aplicación Web con CRUD y Arquitectura en Producción

---

## Portada e Identificación Académica

| Campo | Detalle Institucional |
|---|---|
| **Institución** | INACAP — Sede La Serena |
| **Área Académica** | Área Informática, Ciberseguridad y Telecomunicaciones |
| **Carrera** | Ingeniería en Informática / Analista Programador |
| **Asignatura** | Programación Back End (TI3041) |
| **Docente** | Alex Díaz Araos |
| **Ponderación** | Evaluación Sumativa #3 (30%) |
| **Integrantes del Equipo** | • Alejandro Aracena<br>• Joaquín Pizarro<br>• Matías Codoceo<br>• Matías Contreras |
| **Proyecto** | Sistema de Gestión de Resultados (SGR Municipal) |
| **Fecha de Presentación** | Noviembre de 2026 |

---

## Resumen Ejecutivo

El presente informe documenta la evolución integral del **Sistema de Gestión de Resultados (SGR)** en el marco de la Evaluación Sumativa #3 de Programación Back End. Partiendo de la base desarrollada en la evaluación previa, la solución ha evolucionado desde un prototipo inicial hacia una **aplicación web empresarial para producción**. 

En cumplimiento estricto de los requerimientos de la pauta:
1. **Se eliminó completamente la dependencia de Django Admin** para las operaciones de negocio, trasladando el 100% de la administración y operatoria a interfaces diseñadas con **Django Templates, Formularios Django y Bootstrap**.
2. Se implementó un **sistema de seguridad robusto** con autenticación, cierre de sesión, recuperación de contraseña mediante correo electrónico con tokens criptográficos de un solo uso, y control de acceso basado en perfiles (Administrador, Supervisor/Delegado y Administrativo/Funcionario) sincronizados con los grupos nativos de Django (`auth.Group`).
3. Al tratarse de un equipo de **4 integrantes**, se diseñaron y habilitaron **8 mantenedores CRUD completos** y **4 transacciones operacionales** que modelan fielmente la lógica municipal.
4. La arquitectura fue desplegada en **AWS EC2 (IP elástica `54.83.57.24`)** sobre **Amazon Linux 2023**, contenerizada con **Docker**, persistida en **MySQL 8.4** mediante volúmenes seguros, expuesta bajo **HTTPS con certificados Let's Encrypt** gestionados por **Nginx**, y auditada mediante una instancia segura de **phpMyAdmin**.
5. Se incluye evidencia del uso asistido de **Inteligencia Artificial** como acelerador del desarrollo, modelado de pruebas y scripts de despliegue inmutable.

---

## Índice General

1. [Descripción del Proyecto](#1-descripción-del-proyecto)
   - 1.1 Objetivo General y Específicos
   - 1.2 Problemática Abordada y Contexto Municipal
   - 1.3 Alcance y Funcionalidades Desarrolladas
2. [Seguridad y Control de Acceso](#2-seguridad-y-control-de-acceso)
   - 2.1 Estructura de Roles y Niveles de Acceso
   - 2.2 Sistema de Grupos y Permisos de Django
   - 2.3 Flujo de Autenticación y Protección de Vistas
   - 2.4 Flujo Completo de Recuperación de Contraseña por Correo y Token
3. [Base de Datos y Persistencia ORM](#3-base-de-datos-y-persistencia-orm)
   - 3.1 Modelo Entidad-Relación (DER)
   - 3.2 Esquema Relacional en MySQL 8.4 y Django Migrations
   - 3.3 Consistencia de Datos, Bajas Lógicas e Integridad Referencial
   - 3.4 Auditoría de Tablas en Producción con phpMyAdmin
4. [Evidencia de Interfaces de Usuario (Django Templates)](#4-evidencia-de-interfaces-de-usuario-django-templates)
   - 4.1 Supresión Absoluta de Django Admin
   - 4.2 Interfaces de Acceso y Recuperación de Contraseña
   - 4.3 Dashboards Diferenciados por Perfil
   - 4.4 Los 8 Mantenedores CRUD Implementados
   - 4.5 Las 4 Transacciones Operacionales Funcionales
   - [4.6 Beneficios por delegación: validación local](#46-beneficios-por-delegación-validación-local)
5. [Evidencia de Infraestructura y Despliegue en AWS EC2](#5-evidencia-de-infraestructura-y-despliegue-en-aws-ec2)
   - 5.1 Arquitectura en la Nube y Topología de Servidor
   - 5.2 Configuración Docker, MySQL 8.4 y Volúmenes Persistentes
   - 5.3 Proxy Inverso Nginx y Certificados SSL/TLS Let's Encrypt
   - 5.4 Verificación de Conectividad y Ejecución en Navegador
6. [Evidencia de Control de Versiones en GitHub](#6-evidencia-de-control-de-versiones-en-github)
   - 6.1 Repositorio y Políticas de Ramas
   - 6.2 Historial de Commits Incrementales y Convenciones
   - 6.3 Archivos de Configuración (`.gitignore`, `README.md`)
7. [Evidencia de Uso de Herramientas de Inteligencia Artificial](#7-evidencia-de-uso-de-herramientas-de-inteligencia-artificial)
   - 7.1 Metodología de IA como Apoyo al Desarrollo
   - 7.2 Prompts Utilizados, Respuestas y Aplicación Práctica
   - 7.3 Impacto en la Calidad, Cobertura y Seguridad del Software
8. [Conclusiones](#8-conclusiones)

---

## 1. Descripción del Proyecto

### 1.1 Objetivo General y Específicos

#### Objetivo General
Evolucionar el **Sistema de Gestión de Resultados (SGR)** hacia una aplicación web integral, segura y desacoplada de la interfaz administrativa por defecto de Django, desplegándola en un entorno de producción en la nube (AWS EC2) con base de datos relacional y control de acceso granular por perfiles, asegurando la trazabilidad de metas y actividades comunitarias.

#### Objetivos Específicos
* **Desacoplar la administración:** Desarrollar interfaces nativas con Django Templates y Bootstrap para todos los mantenedores y flujos de negocio, inhabilitando el acceso a `/admin/` para usuarios finales.
* **Implementar seguridad por capas:** Construir un sistema de control de acceso multinivel (Administrador, Supervisor/Delegado, Administrativo/Funcionario) respaldado por la autenticación nativa de Django y grupos de permisos.
* **Asegurar la recuperación de credenciales:** Habilitar un flujo seguro de restablecimiento de contraseña mediante tokens cifrados enviados por correo electrónico.
* **Garantizar la integridad del negocio:** Modelar 8 mantenedores y 4 transacciones operacionales cumpliendo las reglas de negocio municipal, priorizando la desactivación lógica para conservar la coherencia histórica de las metas.
* **Operar en producción real:** Desplegar la solución en una instancia AWS EC2 mediante contenedores Docker con MySQL 8.4, proxy Nginx y cifrado HTTPS obligatorio.

### 1.2 Problemática Abordada y Contexto Municipal

En las municipalidades, las delegaciones territoriales gestionan compromisos comunitarios, solicitudes vecinales y cumplimiento de metas fijadas para distintos cargos de funcionarios públicos. Previo a la implementación del SGR:
1. La recolección de evidencias de trabajo en terreno se realizaba mediante planillas ofimáticas dispersas o canales informales, impidiendo la trazabilidad del cumplimiento.
2. Los delegados municipales carecían de un panel operacional unificado donde supervisar el cumplimiento de metas del equipo y verificar las solicitudes en curso.
3. El uso de consolas genéricas (como Django Admin) en entornos productivos introducía severos riesgos de seguridad y errores operacionales, al permitir que operadores sin conocimientos técnicos manipularan registros de bajo nivel sin pasar por las validaciones de negocio del sistema.

El SGR resuelve esta problemática ofreciendo una plataforma adaptativa, accesible tanto desde estaciones de escritorio como dispositivos móviles, permitiendo a funcionarios registrar actividades con fotografías y a supervisores validar evidencias y ponderaciones en tiempo real.

### 1.3 Alcance y Funcionalidades Desarrolladas

De acuerdo a la pauta de evaluación para un equipo de **cuatro integrantes** (base de 2 mantenedores y 1 transacción + 2 mantenedores y 1 transacción por integrante adicional), el sistema abarca:

```mermaid
flowchart TD
    subgraph SGR["Sistema de Gestión de Resultados (SGR)"]
        subgraph ModAuth["Módulo de Seguridad y Cuentas"]
            AUTH1["Autenticación & Logout"]
            AUTH2["Recuperación de Contraseña (Token + SMTP)"]
            AUTH3["Perfiles de Usuario & Grupos Django"]
            AUTH4["Dashboards Diferenciados"]
        end
        
        subgraph ModMant["8 Mantenedores CRUD"]
            M1["M1: Gestión de Usuarios"]
            M2["M2: Delegaciones Municipales"]
            M3["M3: Cargos Funcionales"]
            M4["M4: Ítems de Gestión"]
            M5["M5: Períodos Operacionales"]
            M6["M6: Metas Ponderadas por Ítem/Período"]
            M7["M7: Organizaciones Comunitarias"]
            M8["M8: Reglas de Alertas y Campana"]
        end
        
        subgraph ModTrans["4 Transacciones Operacionales"]
            T1["T1: Registro & Validación de Actividades con Evidencia"]
            T2["T2: Gestión de Solicitudes y Conversión a Compromiso"]
            T3["T3: Registro & Control de Ausencias de Funcionarios"]
            T4["T4: Registro Territorial de Felicitaciones y Reclamos"]
        end
    end
```

---

## 2. Seguridad y Control de Acceso

### 2.1 Estructura de Roles y Niveles de Acceso

El sistema establece una jerarquía de acceso estricta basada en el principio de mínimo privilegio:

| Rol del Sistema | Nivel de Acceso Académico | Perfil Operacional en el SGR | Alcance de Datos y Operaciones |
|---|---|---|---|
| **Administrador** | **Acceso total al sistema** | Administrador General / Coordinador Central | Acceso irrestricto a todos los mantenedores maestros, gestión de usuarios, auditoría, configuración de reglas globales y visualización consolidada de todas las delegaciones. |
| **Supervisor** | **Permisos intermedios** | Delegado Municipal | Supervisión acotada a su propia delegación territorial: validación de actividades del equipo, revisión del Tubo de solicitudes, gestión de organizaciones comunitarias asignadas y visualización del panel operacional. |
| **Administrativo** | **Permisos mínimos** | Funcionario Operativo en Terreno | Registro de actividades propias con respaldo fotográfico, consulta de su cumplimiento individual de metas, visualización de solicitudes asignadas e ingreso de felicitaciones/reclamos vecinales. |

### 2.2 Sistema de Grupos y Permisos de Django

Para evitar permisos arbitrarios o desalineados de la lógica de negocio, se implementó una **sincronización estricta entre el rol del usuario y los grupos de Django (`auth.Group`)**:
* En el modelo `cuentas.Usuario`, al asignar o actualizar el campo `rol`, un manejador transaccional en el guardado (`save()`) remueve automáticamente pertenencias obsoletas e incorpora al usuario al grupo correspondiente: `Administrador`, `Delegado` o `Funcionario`.
* A cada grupo se le asociaron los `auth.Permission` requeridos mediante la migración `cuentas.0004_grupos_perfil`.
* **Protección Multi-Tenant Territorial:** Las vistas de negocio no se limitan a chequear permisos genéricos de Django (`has_perm`), sino que validan la pertenencia territorial a nivel del QuerySet en el ORM. Un Delegado no puede inspeccionar ni aprobar actividades pertenecientes a una delegación ajena.

### 2.3 Flujo de Autenticación y Protección de Vistas

* **Login:** Implementado mediante una vista basada en clases derivada de `django.contrib.auth.views.LoginView` con plantilla adaptada en Bootstrap (`templates/cuentas/login.html`), validando credenciales cifradas y estableciendo cookies de sesión seguras (`HttpOnly`, `SameSite=Lax`).
* **Logout:** Invalida la sesión en el servidor y redirige al usuario a la página de ingreso mediante método POST para prevenir ataques de falsificación de peticiones en sitios cruzados (CSRF).
* **Protección de Vistas:** Todas las vistas operacionales incorporan `@login_required` o heredan de `LoginRequiredMixin`. Cualquier intento de acceso anónimo redirige a `/login/?next=<ruta>`.
* **Restricción por Rol:** Decoradores personalizados (`@role_required`) y mixins verifican en el despacho HTTP (`dispatch`) si el usuario autenticado cuenta con el rol adecuado; de lo contrario, se genera una respuesta HTTP 403 Prohibido con una plantilla accesible y explicativa.

### 2.4 Flujo Completo de Recuperación de Contraseña por Correo y Token

El mecanismo de recuperación cumple con los seis pasos obligatorios de la pauta de evaluación:

```mermaid
sequenceDiagram
    autonumber
    actor Usuario
    participant Web as SGR Web (Django)
    participant SMTP as Servidor Correo (SMTP)
    participant BD as Base de Datos (MySQL)

    Usuario->>Web: 1. Ingresa correo en /recuperar-contrasena/
    Web->>BD: Busca usuario activo asociado al email
    Web->>Web: 2. Genera token criptográfico temporal y hash seguro (uidb64)
    Web->>SMTP: 3. Envía correo con enlace único de restablecimiento
    SMTP-->>Usuario: Recibe correo electrónico con el link
    Usuario->>Web: 4. Abre enlace /reset/<uidb64>/<token>/
    Web->>Web: Valida token, integridad y ventana de vigencia
    Web-->>Usuario: Muestra formulario de nueva contraseña
    Usuario->>Web: 5. Ingresa y confirma nueva clave
    Web->>BD: Almacena contraseña hasheada (Argon2 / PBKDF2)
    Web-->>Usuario: 6. Muestra confirmación de cambio exitoso y botón de Login
```

1. **Solicitud de recuperación:** El usuario introduce su correo institucional en la vista de restablecimiento.
2. **Generación de token seguro:** Django genera un token criptográfico de un solo uso mediante `PasswordResetTokenGenerator`, ligado al estado actual de la contraseña del usuario y con expiración controlada.
3. **Envío de enlace por correo:** Se envía un correo HTML/texto con el enlace seguro parametrizado con `uidb64` (ID del usuario codificado en base 64) y el `token`.
4. **Validación de token:** Al ingresar a la URL, el sistema valida que el token no haya sido utilizado, que no haya expirado y que corresponda al usuario.
5. **Establecimiento de contraseña:** Se despliega un formulario que exige políticas de complejidad (mínimo de caracteres, no repetición de atributos personales).
6. **Confirmación exitosa:** Al procesar el cambio, la sesión se limpia y se presenta una pantalla de confirmación exitosa invitando a iniciar sesión con las nuevas credenciales.

---

## 3. Base de Datos y Persistencia ORM

### 3.1 Modelo Entidad-Relación (DER)

A continuación se detalla el diagrama entidad-relación representativo del sistema implementado mediante Django ORM y persistido en MySQL 8.4:

```mermaid
erDiagram
    Usuario ||--o{ Actividad : registra
    Usuario }o--|| Delegacion : pertenece
    Usuario }o--|| Cargo : desempena
    Usuario }o--o{ Group : asignado_a
    
    Cargo ||--o{ Item : contiene
    Item ||--o{ MetaItem : pondera
    Periodo ||--o{ MetaItem : calendariza
    Periodo ||--o{ Actividad : agrupa
    
    Item ||--o{ Actividad : clasifica
    Actividad ||--o{ Solicitud : origina_o_asocia
    Delegacion ||--o{ Solicitud : recibe
    Delegacion ||--o{ OrganizacionComunitaria : radica
    Delegacion ||--o{ FelicitacionReclamo : atiende
    Usuario ||--o{ FelicitacionReclamo : registra

    Usuario {
        int id PK
        string username
        string email
        string first_name
        string last_name
        string rol
        boolean is_active
    }

    Delegacion {
        int id PK
        string nombre
        string direccion
        boolean activo
    }

    Cargo {
        int id PK
        string nombre
        string descripcion
        boolean activo
    }

    Item {
        int id PK
        string nombre
        string descripcion
        int cargo_id FK
        boolean activo
    }

    Periodo {
        int id PK
        string nombre
        date fecha_inicio
        date fecha_fin
        boolean cerrado
    }

    MetaItem {
        int id PK
        int item_id FK
        int periodo_id FK
        decimal meta_minima
        decimal ponderador
    }

    Actividad {
        int id PK
        int funcionario_id FK
        int item_id FK
        date fecha_realizacion
        string descripcion
        string estado_validacion
        string foto_evidencia
    }

    Solicitud {
        int id PK
        string folio
        int delegacion_id FK
        int responsable_id FK
        string estado
        date fecha_limite
    }

    OrganizacionComunitaria {
        int id PK
        string nombre
        string tipo
        int delegacion_id FK
        string presidente
        boolean activo
    }

    FelicitacionReclamo {
        int id PK
        string tipo
        int delegacion_id FK
        int funcionario_id FK
        string detalle
        datetime fecha_registro
    }
```

### 3.2 Esquema Relacional en MySQL 8.4 y Django Migrations

* **Motor y Compatibilidad:** Se utilizó **MySQL 8.4 LTS** con motor de almacenamiento **InnoDB**, garantizando cumplimiento estricto de propiedades ACID (Atomicidad, Consistencia, Aislamiento y Durabilidad).
* **Migraciones Incrementales:** La base de datos fue construida sin scripts SQL manuales, empleando el sistema de migraciones de Django (`python manage.py migrate`). En el despliegue de producción se encuentran registradas y aplicadas un total de **39 migraciones** que originan **27 tablas físicas**, distribuidas entre las aplicaciones `cuentas`, `organizacion`, `indicadores`, `actividades`, `agenda` y los módulos internos de Django (`auth`, `contenttypes`, `sessions`).

### 3.3 Consistencia de Datos, Bajas Lógicas e Integridad Referencial

* **Política de Desactivación Lógica vs. Borrado Físico:** En sistemas municipales, la eliminación física de registros maestros destruiría el historial de auditoría y corrompería el cálculo de metas ya cumplidas. Por ello, mantenedores críticos como **Delegaciones**, **Cargos**, **Ítems** y **Organizaciones Comunitarias** implementan bajas lógicas mediante banderas booleanas (`activo = False`).
* **Protección de Claves Foráneas:** Las relaciones hacia catálogos maestros utilizan la regla `on_delete=models.PROTECT`, impidiendo que un administrador elimine por error una delegación o un cargo que posea usuarios o actividades asociadas.
* **Validación de Metas al 100%:** La lógica de asignación de metas por período exige que la suma de ponderadores alcance exactamente el 100%. El sistema resuelve de forma no destructiva la coexistencia de ítems inactivos: congela sus pesos históricos acumulados y exige que los ítems activos completen el porcentaje restante, evitando sobreasignaciones o subasignaciones.

### 3.4 Auditoría de Tablas en Producción con phpMyAdmin

Para dar soporte a la consulta de tablas requerida por el equipo sin poner en peligro la seguridad de la base de datos:
* Se desplegó **phpMyAdmin 5.2** publicado bajo HTTPS (`https://54.83.57.24/phpmyadmin/`) con doble capa de autenticación (`HTTP Basic Auth` en Nginx con usuario `sgr_panel` y autenticación por cookie SQL con usuario `sgr_viewer`), sin exponer el puerto 3306 ni el puerto 8080 a Internet.
* Se configuró un usuario exclusivo de auditoría (`sgr_viewer`) con permisos estrictos de solo lectura (`USAGE`, `SELECT, SHOW VIEW`) sobre la base de datos `sgr` (`evidencias/ec2-phpmyadmin-tablas.png`).
* Se verificó formalmente el rechazo de operaciones de escritura: cualquier instrucción `INSERT`, `UPDATE` o `DELETE` ejecutada por este usuario es bloqueada por el motor con código de error **1142 (Access denied)**, protegiendo las 27 tablas de producción.

---

## 4. Evidencia de Interfaces de Usuario (Django Templates)

### 4.1 Supresión Absoluta de Django Admin

En cumplimiento estricto de la directriz evaluativa:
> *"No se permitirá utilizar Django Admin para realizar las operaciones del sistema. Se evaluará exclusivamente la funcionalidad implementada mediante Django Templates."*

Todas las pantallas del sistema fueron diseñadas e implementadas utilizando **Django Templates, formularios basados en modelos (`ModelForm`) y maquetación responsiva con Bootstrap**. Toda la operatoria de alta, baja lógica, modificación, búsqueda, filtrado y visualización se ejecuta desde interfaces propias.

### 4.2 Interfaces de Acceso y Recuperación de Contraseña

| Vista / Flujo | Descripción Técnica | Evidencia Registrada |
|---|---|---|
| **Inicio de Sesión** | Formulario con feedback visual accesible, mensajes de validación y protección contra ataques de fuerza bruta. | `evidencias/ec2-54-83-57-24-login-https.png` |
| **Recuperación de Contraseña** | Solicitud por email, validación de token y reseteo sin intervención de personal técnico. | `evidencias/ec2-recuperar-clave-correo.png` |

### 4.3 Dashboards Diferenciados por Perfil

La navegación y el panel de inicio se adaptan dinámicamente según el rol del usuario autenticado:

1. **Dashboard Administrador:**
   * Visualización agregada de todas las delegaciones del municipio.
   * Acceso directo a mantenedores maestros: Usuarios, Delegaciones, Cargos, Períodos, Metas y Reglas.
   * Métricas globales de actividades ingresadas y estado de cumplimiento municipal.
2. **Dashboard Supervisor (Delegado Municipal):**
   * Panel operacional focalizado en su delegación.
   * Monitoreo del "Tubo" de solicitudes comunitarias y compromisos territoriales.
   * Cola de actividades pendientes de validación con evidencia fotográfica.
   * Campana de alertas de gestión para casos por vencer o vencidos.
3. **Dashboard Administrativo (Funcionario Operativo):**
   * Vista personal con el avance porcentual de sus metas del período actual.
   * Acceso expedito para registrar nuevas actividades con captura de foto.
   * Listado de compromisos asignados para su ejecución en terreno.

### 4.4 Los 8 Mantenedores CRUD Implementados

| ID | Mantenedor | Operaciones Habilitadas en Template | Controles y Reglas de Negocio | Evidencia Asociada |
|---|---|---|---|---|
| **M1** | **Usuarios** | Crear, Listar, Buscar por nombre/email, Modificar, Asignar Rol y Grupo. | Sincronización automática con `auth.Group`, protección contra autodegradación de permisos. | `evidencias/grupos-perfil-movil.png` |
| **M2** | **Delegaciones** | Crear, Listar, Buscar por nombre, Filtrar activos/inactivos, Editar, Desactivar/Reactivar. | Conteo dinámico de funcionarios asignados; baja lógica con protección referencial. | `evidencias/delegaciones-filtros.png` |
| **M3** | **Cargos** | Crear, Listar, Buscar por nombre/descripción, Filtrar por estado, Modificar, Desactivar/Reactivar. | Vinculación directa con el catálogo de ítems y metas ponderadas. | `evidencias/cargos-filtros.png` |
| **M4** | **Ítems** | Crear, Listar, Buscar por nombre, Filtrar por cargo, Modificar, Desactivar/Reactivar. | Integrado en la pantalla unificada de metas; preserva trazabilidad histórica. | `evidencias/items-inactivos.png` |
| **M5** | **Períodos** | Crear, Listar, Buscar por nombre, Filtrar estado (abierto/cerrado), Apertura/Cierre. | Validación de solapamiento de fechas; períodos cerrados impiden carga extemporánea. | `evidencias/periodos.md` |
| **M6** | **Metas por Ítem** | Crear ponderaciones, Listar, Ajustar porcentajes, Guardado en bloque. | Validación estricta de suma al 100%, cálculo dinámico con ítems inactivos fijos. | `evidencias/metas-inactivas-guardado.png` |
| **M7** | **Organizaciones Comunitarias** | Crear, Listar, Buscar por nombre, Ficha territorial, Modificar, Desactivar. | Mapeo por delegación; formularios optimizados para vista móvil y de escritorio. | `evidencias/organizaciones-movil-despues.png` |
| **M8** | **Reglas de Alertas y Campana** | Listar reglas operacionales, Configurar umbrales de aviso, Campana dinámica. | Notificaciones contextuales según rol sobre plazos vencidos o próximos a vencer. | `evidencias/reglas-alertas-desktop.png` |

### 4.5 Las 4 Transacciones Operacionales Funcionales

| ID | Transacción Operacional | Entidades Involucradas | Flujo y Lógica de Negocio |
|---|---|---|---|
| **T1** | **Registro y Validación de Actividades con Evidencia** | `Funcionario`, `Item`, `Periodo`, `Actividad`, `EvidenciaFoto`, `Delegado` | El funcionario registra la labor realizada vinculada a un ítem y adjunta evidencia fotográfica. El delegado revisa la evidencia en su bandeja, aprueba o rechaza con observaciones y el ORM calcula la elegibilidad de puntaje hacia la meta. |
| **T2** | **Gestión de Solicitudes y Conversión a Compromiso** | `Solicitud`, `Delegacion`, `OrganizacionComunitaria`, `Funcionario`, `Actividad` | Recepción de requerimiento vecinal, asignación a un funcionario responsable con fecha límite, seguimiento de avances en el Tubo y posterior conversión a actividad oficial sin duplicidad de cómputo. |
| **T3** | **Registro y Control de Ausencias de Funcionarios** | `Funcionario`, `Periodo`, `RegistroAusencia`, `MetaItem` | Registro formal de licencias o permisos administrativos que ajusta proporcionalmente la exigencia de metas individuales para el funcionario sin alterar la pauta general del cargo. |
| **T4** | **Registro Territorial de Felicitaciones y Reclamos** | `FelicitacionReclamo`, `Delegacion`, `Funcionario`, `Ciudadano` | Flujo con dos tipologías de atención comunitaria por delegación, registro de folio y detalle, manteniendo la trazabilidad del servicio municipal sin alterar el puntaje de metas. |

---

### 4.6 Beneficios por delegación: validación local

El flujo de [Beneficios por delegación](beneficios-flujo-objetivo.md) se comprobó en Ego Lite con datos ficticios y almacenamiento aislado. Esta evidencia corresponde a la rama de integración, **no al despliegue de AWS descrito más adelante**.

| Prueba | Resultado observado |
|---|---|
| Alta y habilitación | El Delegado creó un beneficio desde el formulario para su propia delegación. El sistema abrió Habilitaciones con el nuevo beneficio seleccionado. En el recorrido integral, una habilitación por cargo permitió al Funcionario inscribir sin seleccionar una asignación de cierre. |
| Cierre y puntaje | El Delegado eligió un ítem por cargo y cerró las inscripciones de su delegación. Se generó una actividad con constancia pendiente. Tras aprobar la constancia y guardar la decisión «Puntúa», la meta ficticia del Funcionario mostró 1 de 1. |
| Evidencia complementaria | El Funcionario subió un PNG ficticio. El titular y el Delegado de su delegación descargaron el mismo archivo; el Delegado de otra delegación recibió HTTP 404. |
| Reporte | Se observó una inscripción, una constancia y la delegación cerrada, sin columnas de entrega. |

El ensayo aditivo en SQLite conservó el historial tras migrar y revertir. En MySQL 8.4 desechable pasaron tres pruebas: el cierre incluye el alta confirmada antes del bloqueo, rechaza altas posteriores al cierre y respeta el último cupo global. La revisión independiente ejecutable no se completó porque el preparador no admite este worktree. El flujo permanece desactivado por defecto y no se migró la base real.

## 5. Evidencia de Infraestructura y Despliegue en AWS EC2

### 5.1 Arquitectura en la Nube y Topología de Servidor

La solución se encuentra operando en la nube pública de Amazon Web Services bajo una arquitectura de aislamiento por capas:

```mermaid
flowchart LR
    subgraph Internet["Usuarios en Internet"]
        Browser["Navegador Web (Cliente)"]
    end

    subgraph AWS["AWS Cloud (us-east-1)"]
        subgraph EC2["Instancia EC2: 54.83.57.24 (Amazon Linux 2023)"]
            subgraph Host["Nivel Host"]
                NGINX["Nginx Proxy Inverso (80 / 443 HTTPS)"]
                Certbot["Certbot Let's Encrypt (Systemd Timer)"]
                StaticFiles["/srv/sgr/static/ & media/"]
            end
            
            subgraph DockerNetwork["Red Interna Docker (bridge privado)"]
                Gunicorn["Django 6.1 + Gunicorn (Python 3.13) :8000"]
                MySQL["MySQL 8.4 Server :3306 (No expuesto)"]
                PMA["phpMyAdmin 5.2 :8080 (Loopback)"]
            end
            
            subgraph Storage["Almacenamiento Persistente"]
                VolMySQL[("Volumen Docker: sgr-mysql-data")]
            end
        end
    end

    Browser -->|HTTPS 443 / TLS| NGINX
    NGINX -->|Proxy Pass 127.0.0.1:8000| Gunicorn
    NGINX -->|Archivos Estáticos| StaticFiles
    NGINX -->|Proxy Seguro /phpmyadmin/| PMA
    Gunicorn -->|Conexión TCP Interna| MySQL
    PMA -->|Conexión Solo Lectura| MySQL
    MySQL -.-> VolMySQL
```

### 5.2 Configuración Docker, MySQL 8.4 y Volúmenes Persistentes

* **Instancia:** AWS EC2 `t3.small` ejecutando **Amazon Linux 2023 x86_64**, provista de IP elástica pública `54.83.57.24`.
* **Contenedores y Aislamiento:**
  * Aplicación empaquetada como imagen `sgr-app:academic` con **Python 3.13** y servidor WSGI **Gunicorn**.
  * Contenedor oficial `mysql:8.4` aislado de la red pública.
* **Persistencia Asegurada:** Los datos de MySQL se encuentran montados en el volumen Docker persistente `sgr-mysql-data`, asegurando que reinicios de contenedores o despliegues de nuevas versiones de código no ocasionen pérdida de información.

### 5.3 Proxy Inverso Nginx y Certificados SSL/TLS Let's Encrypt

* **Terminación TLS:** Nginx recibe todo el tráfico externo en el puerto 443. Cualquier petición no cifrada dirigida al puerto 80 es redirigida inmediatamente mediante código HTTP 308/301 hacia HTTPS.
* **Certificado Válido:** Emitido por **Let's Encrypt** para la dirección `54.83.57.24`, garantizando el cifrado de datos en tránsito entre el navegador y el servidor.
* **Renovación Automatizada:** Programada mediante el servicio `sgr-certbot.timer` que ejecuta chequeos diarios con `--dry-run` comprobado.

### 5.4 Verificación de Conectividad y Ejecución en Navegador

A continuación se resumen las comprobaciones empíricas realizadas sobre el servidor activo:

| Prueba de Conectividad | Destino / Comando | Código / Respuesta Obtenida | Estado |
|---|---|---|---|
| HTTP Redirección | `http://54.83.57.24/` | `HTTP 308 Permanent Redirect` → `https://54.83.57.24/` | **Aprobado** |
| Acceso HTTPS Aplicación | `https://54.83.57.24/login/` | `HTTP 200 OK` (Página de Login servida) | **Aprobado** |
| Acceso phpMyAdmin sin Clave | `https://54.83.57.24/phpmyadmin/` | `HTTP 401 Unauthorized` (Basic Auth Challenge) | **Aprobado** |
| Acceso phpMyAdmin Autenticado | `https://54.83.57.24/phpmyadmin/` | `HTTP 200 OK` (Estructura de 27 tablas visible) | **Aprobado** |
| Prueba de Puerto MySQL Externo | `nc -zv 54.83.57.24 3306` | Conexión denegada / Filtrada por Security Group | **Aprobado** |

---

## 6. Evidencia de Control de Versiones en GitHub

### 6.1 Repositorio y Políticas de Ramas

* **URL del Repositorio:** [https://github.com/Jano03op/Sistema-SGR.git](https://github.com/Jano03op/Sistema-SGR.git)
* **Gestión de Ramas:** Se utilizó una estrategia modular de ramas por funcionalidad (`feat/*`) y correcciones focalizadas (`fix/*`), evitando modificaciones directas en la rama principal sin validación previa.

### 6.2 Historial de Commits Incrementales y Convenciones

El proyecto evidencia un proceso de desarrollo iterativo e incremental basado en el estándar **Conventional Commits**:
* `feat(auth): enforce fixed profile groups without widening access`
* `feat(organizacion): register scoped felicitaciones and complaints`
* `feat(deploy): add trusted IP TLS and private phpMyAdmin setup`
* `feat(deploy): publish protected read-only phpMyAdmin over HTTPS`
* `feat(indicadores): unify items and goals workspace with preserved drafts`
* `test(indicadores): ensure 100 percent goal validation with inactive items`

Cada commit representa una unidad de trabajo verificable respaldada por pruebas automatizadas (la suite del proyecto supera las 900 pruebas unitarias y de integración aprobadas).

### 6.3 Archivos de Configuración

* **`.gitignore`:** Configurado rigurosamente para prevenir la filtración involuntaria de claves privadas (`.pem`), bases de datos SQLite temporales (`*.sqlite3`), variables de entorno (`.env`), entornos virtuales (`.venv/`) y archivos temporales del sistema operativo.
* **`README.md`:** Documento actualizado que detalla los prerrequisitos de instalación local, la estructura de carpetas, comandos para ejecutar la suite de pruebas y lineamientos de despliegue.

---

## 7. Evidencia de Uso de Herramientas de Inteligencia Artificial

### 7.1 Metodología de IA como Apoyo al Desarrollo

El equipo integró herramientas de Inteligencia Artificial de forma metodológica, actuando como un copiloto de arquitectura de software bajo la filosofía: **"Los conceptos y la arquitectura guían; la IA asiste y el desarrollador valida"**. 

La IA fue empleada para:
1. Diseñar migraciones complejas con integridad relacional.
2. Formular suites de pruebas unitarias exhaustivas con cobertura de casos borde.
3. Crear scripts inmutables de despliegue y hardening para AWS EC2.

### 7.2 Prompts Utilizados, Respuestas y Aplicación Práctica

A continuación se presentan tres casos representativos de uso práctico de IA durante el ciclo de vida del proyecto:

#### Caso 1: Sincronización Automática de Grupos y Roles de Django

* **Prompt Utilizado:**
  > *"Necesito que en el modelo cuentas.Usuario de Django, cada vez que se cree o edite un usuario y se modifique su campo `rol` ('administrador', 'delegado', 'funcionario'), el usuario se sincronice automáticamente con el grupo `auth.Group` correspondiente. Debe ser atómico, remover grupos previos y no permitir que se queden sin grupo ni reciban grupos incompatibles. ¿Cuál es el patrón recomendado sin generar llamadas recursivas en el método save()?"*

* **Respuesta Obtenida:**
  La IA propuso desacoplar la sincronización mediante el método `save()` controlando el ciclo con `super().save(*args, **kwargs)` y ejecutando una actualización de relaciones `m2m` inmediata mediante `self.groups.set([grupo_correspondiente])`, complementado con una migración de datos para crear los grupos iniciales con sus permisos específicos.

* **Aplicación Práctica en el Código:**
  Se implementó en `cuentas/models.py` asegurando que ningún usuario pueda tener un rol en el sistema sin su correspondiente grupo de permisos de Django, complementado por la migración `cuentas.0004_grupos_perfil.py` y validado mediante 15 pruebas unitarias automatizadas.

---

#### Caso 2: Ponderación de Metas al 100% con Ítems Inactivos

* **Prompt Utilizado:**
  > *"Tengo un modelo de asignación de metas donde la suma de ponderadores por cargo y período debe dar exactamente 100%. Sin embargo, si un ítem fue desactivado lógicamente, no debe poder editarse su ponderador pero su peso histórico debe considerarse para no quebrar el historial. ¿Cómo diseñar la validación en Django Forms para que compute la suma reteniendo los ítems inactivos sin alterar la base de datos?"*

* **Respuesta Obtenida:**
  La IA generó una función de validación para `clean()` que segmenta el QuerySet: suma los pesos de los ítems inactivos existentes en la base de datos como una constante fija inmutable, y valida que la suma de los valores ingresados en el formulario para los ítems activos sea exactamente igual a `100 - suma_inactivos`.

* **Aplicación Práctica en el Código:**
  Se incorporó en `indicadores/views.py` y `indicadores/forms.py`. Esto permitió resolver el defecto donde desactivar un ítem rompía la pantalla de metas, permitiendo a los delegados balancear metas activas manteniendo la coherencia contable del 100%.

---

#### Caso 3: Despliegue Inmutable y Validación de Paquetes en AWS EC2

* **Prompt Utilizado:**
  > *"Diseña un script en Bash y Python para empaquetar una release inmutable de Django desde Git (`git archive`), validar mediante hash SHA-256 que no se incluyan archivos sensibles (.env, claves .pem, base sqlite) y transferirlo a una instancia EC2 con Amazon Linux 2023 para su arranque con Docker sin requerir clonar el repositorio Git dentro del servidor."*

* **Respuesta Obtenida:**
  La IA estructuró un flujo de release en tres piezas: `git archive` filtrando directorios de desarrollo, un validador `validate_release.py` que inspecciona la tabla de contenidos del tarball antes de la transmisión, y un script `bootstrap.sh` en el servidor que extrae el paquete en una ruta segura (`/root/sgr-release/`) y ejecuta `docker compose up -d --build`.

* **Aplicación Práctica en el Código:**
  Se crearon `deploy/aws/validate_release.py` y `deploy/aws/bootstrap.sh`. El procedimiento se ejecutó con éxito en el servidor `54.83.57.24`, garantizando un despliegue limpio, reproducible y libre de credenciales filtradas.

### 7.3 Impacto en la Calidad, Cobertura y Seguridad del Software

La asistencia de IA permitió:
* Elevar la suite de pruebas automatizadas a **más de 900 tests aprobados**, garantizando regresión cero en cada cambio.
* Anticipar vulnerabilidades de seguridad (como inyecciones SQL, elevación de privilegios horizontal o exposición de puertos internos).
* Reducir drásticamente los tiempos de configuración de infraestructura en la nube, permitiendo al equipo concentrarse en la lógica de negocio y en la experiencia de usuario.

---

## 8. Conclusiones

La realización de la Evaluación Sumativa #3 representó un salto cualitativo fundamental en el desarrollo del **Sistema de Gestión de Resultados (SGR)**:

1. **Madurez Arquitectónica:** Se superó con éxito la etapa de prototipo escolar basada en Django Admin, alcanzando una arquitectura web desacoplada, donde cada interacción del usuario se gestiona mediante interfaces intuitivas, responsivas y seguras desarrolladas con Django Templates y Bootstrap.
2. **Seguridad y Control de Acceso:** La separación estricta de 3 roles sincronizados con los grupos nativos de Django y la implementación de un flujo de recuperación de contraseña basado en estándares de la industria garantizan la protección y confidencialidad de la información municipal.
3. **Robustez en la Nube:** La puesta en marcha en AWS EC2 bajo contenedores Docker, base de datos relacional MySQL 8.4 persistida y cifrado SSL con Let's Encrypt demuestra la capacidad de llevar una solución académica a condiciones reales de operación empresarial.
4. **Desarrollo Asistido por IA:** La integración crítica y metodológica de herramientas de Inteligencia Artificial demostró ser un catalizador clave para la excelencia técnica, permitiendo un desarrollo ágil, respaldado por una cobertura de pruebas exhaustiva y un código limpio y mantenible.

El proyecto cumple en su totalidad con los requisitos exigidos por la pauta de evaluación y sienta una base sólida para futuras expansiones operacionales del municipio.
