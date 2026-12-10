# Almacen Mator

Real-world Warehouse Management System (WMS) designed to support daily warehouse operations, including inventory control, order preparation, task tracking, and virtual warehouse mapping.

<img width="1438" height="910" alt="Captura de pantalla 2026-10-28 154934" src="https://github.com/user-attachments/assets/1b0cd393-e1d7-4a95-ba56-1147cd07dfbc" />


Key Features
Multi-Warehouse Management
Manage multiple warehouses from a single platform.
Real-time stock visibility across all warehouses.
Inter-warehouse stock transfers.
Unified inventory control.
Inventory & Location Control
Real-time stock monitoring.
Product location tracking.
Complete inventory visibility.
Warehouse map visualization.
Space Optimization
Pallet capacity calculation by area.
Occupancy monitoring by sector.
Occupancy monitoring by warehouse.
Global occupancy analytics.
Available space tracking.
Mobile Operations
PDA support for warehouse operations.
Mobile-friendly workflows.
Fast product lookup and stock verification.
Operational Intelligence
Know exactly what material is stored in each sector.
Track available and occupied pallet positions.
Measure occupancy percentages by:
Sector
Warehouse
Entire operation

Warehouse Capacity Management
Almacén Mator not only manages inventory, but also warehouse capacity.

The system provides:

Pallet capacity per sector
Current pallet occupancy
Occupancy percentage by sector
Occupancy percentage by warehouse
Total occupancy percentage across all warehouses
Material visibility for every storage area
Available storage space calculation
This allows warehouse operators to make data-driven decisions about storage allocation and stock distribution.

Why This Project Is Different
Unlike most inventory applications, Almacén Mator was developed to solve real operational challenges in an active warehouse environment.

The platform combines inventory management, warehouse mapping, capacity planning, occupancy monitoring, and inter-warehouse logistics in a single system used daily by warehouse personnel.

Virtual Warehouse
Visual representation of warehouse sectors, pallet positions, and occupancy.
The inventory can be downloaded as a print-ready Excel workbook or printed directly,
for an individual warehouse or all warehouses. Both reports include a material and
code summary and the stock detail by location.
Access requires signing in on the home page with one of the configured passwords
(the session is kept for 30 days in a signed cookie until "Cerrar sesión" is used).
Except for SAT, every login grants the common sections (Entrada, Finalizados, Reportes, Ventas) plus:
`ALBARANES_PASSWORD` → Procesando; `EQUIPOS_PASSWORD` / `EQUIPOS_PASSWORD_ADICIONAL` →
Equipos; `ALMACEN_VIRTUAL_PASSWORD`, `ALMACEN_VIRTUAL_PASSWORD_ADICIONAL`,
`ALMACEN_VIRTUAL_PASSWORD_TERCERA` or `CEO_PASSWORD` → Virtual Warehouse;
`USUARIO_VENTAS_ONLINE` → everything except Procesando. Optionally set `SESION_SECRET`
to sign sessions with a dedicated secret.
`SAT_PASSWORD` grants only Entrada, Finalizados and Reportes. It must differ from
every other configured login password; otherwise the shared password is rejected.
<img width="1893" height="889" alt="Captura de pantalla 2026-10-28 155229" src="https://github.com/user-attachments/assets/afb705f1-beaf-4900-b02b-fe4a4677dc62" />
<img width="1898" height="907" alt="Captura de pantalla 2026-10-28 155253" src="https://github.com/user-attachments/assets/673282b6-28cb-4c9c-87c4-7954531b7e52" />

Inventory Control
Real-time inventory updates after processing delivery notes.
Delivery notes can be cancelled from Procesando with confirmation and a required
comment. Previously deducted stock is returned to its original locations when
capacity and stock metadata permit; otherwise cancellation is blocked for review.
Cancelled notes and their reason remain visible in Finalizados and Reportes.
<img width="1429" height="906" alt="Captura de pantalla 2026-10-28 155049" src="https://github.com/user-attachments/assets/4dd07fd7-0f7f-4bc6-9aaa-8fe41c88ff44" />
<img width="1445" height="908" alt="Captura de pantalla 2026-10-28 155031" src="https://github.com/user-attachments/assets/7790c04d-184a-47f6-bce7-0196e0156507" />

<img width="1436" height="815" alt="Captura de pantalla 2026-10-28 155131" src="https://github.com/user-attachments/assets/a2657d61-cd08-425f-ac22-ffb8c263c75a" />


Technology Stack
Backend Development
Python
Flask
SQLAlchemy
REST API development
Database
PostgreSQL
Neon Serverless Database
Cloud & Deployment
Render
GitHub
Continuous Deployment
Integrations
Telegram Bot API
Automated warehouse notifications
Warehouse Systems
Inventory Management
Stock Synchronization
Delivery Note Processing
Warehouse Occupancy Analytics
Multi-Warehouse Operations
Frontend
HTML5
CSS3
JavaScript
Responsive User Interface
Development Tools
Git
GitHub
GitHub Copilot
Visual Studio Code
Software Architecture
Relational Database Design
Warehouse Process Modelling
Business Logic Automation
Real-Time Inventory Tracking
Decision Support Systems

Las fotos de preparación se guardan como archivos locales; Neon solo almacena
su ruta. El servidor elimina las fotos a partir de los 7 días desde su captura
y deja intactos los demás datos del albarán. Para fotos antiguas sin fecha de
procesado se usa la fecha de modificación del archivo. La limpieza se ejecuta
al arrancar el servicio y cada minuto mientras esté activo. El flujo
`render-keepalive.yml` ayuda a despertar Render, pero una interrupción del
servicio o del flujo puede retrasar la limpieza. Render gratuito tiene un
sistema de archivos efímero, por lo que las fotos pueden desaparecer antes.
En Render debe estar aplicado el comando de inicio de `render.yaml`.
