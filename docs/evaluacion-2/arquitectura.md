# Arquitectura SGR: implementación local y destino preparado

Anexo del [informe](informe.md). Las flechas representan dependencia o flujo indicado, no servicios remotos comprobados. Se reutiliza la separación modular de image11 del informe original; el cálculo actual reside en Agenda. Los diagramas son esquemas Mermaid, no una certificación de notación UML ni evidencia de renderizado.

## Vistas 4+1

| Vista | Representación y vínculo verificable |
|---|---|
| Lógica | Usuario, Delegación y Cargo sustentan Ítem, Período y MetaItem; Actividad se relaciona con Evidencia y Validacion. Agenda consulta estos dominios sin introducir un modelo de compromiso demostrado. Véanse [selectores](../../agenda/selectores.py) y [modelos de actividades](../../actividades/models.py) |
| Desarrollo | Cinco aplicaciones Django y configuración transversal; componentes del diagrama siguiente. [Vistas](../../agenda/views.py), selectores y cálculo separados en Agenda |
| Procesos | Petición → autenticación/autorización → vista → consulta o validación → ORM → respuesta. Agenda solo GET; las escrituras permanecen en módulos canónicos. [CP-AGE-002](plan-pruebas.md) comprueba rechazo POST |
| Física | Equipo local con Django y SQLite hoy; una EC2 con Nginx, aplicación y MySQL como destino preparado, no desplegado |
| +1: escenarios | Login y consulta por rol (CP-LOGIN-001/CP-AGE-002); pauta válida y rechazo sin cambios (CP-IND-001/002); lectura autorizada de imagen en pruebas de Actividades. Ampliación de lectura/escritura de compromisos del Tubo: pendiente, no escenario aprobado |

## Componentes actuales

```mermaid
flowchart TD
    B[Navegador] --> V[Vistas Django y autorización]
    V --> T[Templates por aplicación]
    V --> C[Cuentas: identidad y permisos]
    V --> O[Organización: delegaciones y cargos]
    V --> I[Indicadores: ítems períodos y metas]
    V --> A[Actividades: registro evidencia validación]
    V --> G[Agenda: consultas y cálculo de cumplimiento]
    C --> O
    I --> O
    A --> C
    A --> I
    G --> C
    G --> O
    G --> I
    G --> A
    C --> ORM[ORM Django]
    O --> ORM
    I --> ORM
    A --> ORM
    ORM --> DB[(SQLite local)]
    A --> M[Archivos privados mediante vista autorizada]
    CFG[Config: rutas y ajustes] -. configura .-> V
```

Se muestra dependencia de Agenda respecto de los dominios consultados; sus selectores usan ORM. No se presupone que cada aplicación tenga procesos o servidores independientes.

## Entorno local vigente

```mermaid
flowchart LR
    B[Navegador local] --> D[Django en equipo de desarrollo]
    D --> S[(SQLite local)]
    D --> M[Archivos locales con autorización Django]
    TEST[Runner automatizado] --> MEM[(SQLite efímera en memoria)]
```

La base local existente no se migra ni se copia durante esta revisión documental. El nombre histórico `db.sqlite3` de image12 no debe interpretarse como selección actual: el README documenta la base del equipo y su configuración por entorno.

## Despliegue preparado, NO desplegado

```mermaid
flowchart TD
    U[Navegador externo] -->|HTTPS 443 previsto| N
    U -->|HTTP 80 solo redirección prevista| N
    subgraph EC2[Una EC2 AL2023 t3.small en us-east-1 - destino preparado]
        N[Nginx del host: TLS académico previsto]
        N -->|127.0.0.1:8000| APP[Docker: Python 3.13 Gunicorn Django]
        N --> STATIC[Static del host]
        APP -->|Red Docker privada 3306 sin puerto publicado| MYSQL[Docker: MySQL 8.4]
        MYSQL --> VOL[(Volumen persistente MySQL)]
        APP --> MEDIA[Media privada del host: vista Django autorizada]
    end
```

No existe servidor DB separado en este diseño. Nginx solo dispone de alias para static: `/media/` devuelve 404; las imágenes se solicitan por la ruta autorizada de Django, nunca por alias público. El certificado autofirmado previsto no es de confianza pública. Gunicorn no se publica fuera de loopback; MySQL no publica 3306.

## Correspondencia y brechas

La [guía preparada](../../deploy/aws/README.md), [Dockerfile](../../deploy/aws/Dockerfile) y [plantilla Nginx](../../deploy/aws/nginx.conf.example) sustentan el destino, no su ejecución. Image12 original separaba aplicación y BD y rotulaba producción prevista: se reemplaza conceptualmente por el esquema de una sola EC2, sin alterar el Word. El inventario/SSH no demuestra que estos nodos de software estén instalados.

Image10 de clases omite agenda/compromisos; su revisión queda futura y no autoriza nuevas clases. Los estados de evidencia actuales no equivalen a estados operativos de compromisos. Faltan build, MySQL, migraciones, TLS y escenarios externos para afirmar coincidencia con una implementación AWS real.
