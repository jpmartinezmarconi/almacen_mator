import os

import streamlit as st
from utils.auth import require_login
from utils.branding import mostrar_logo
from utils.db import get_conn
from utils.csv_storage import guardar_albaran_finalizado
from utils.excel import excel_albaran


def datos_excel(albaran):
    id_, nombre, empresa, solicitado_por, materiales, comentario, entrega, estado, observaciones, _, fecha, _, numero_serie = albaran
    return id_, {
        "nombre": nombre,
        "empresa": empresa,
        "solicitado_por": solicitado_por,
        "materiales": materiales,
        "comentario": comentario,
        "envio_recogida": entrega,
        "estado": estado,
        "observaciones": observaciones,
        "fecha": fecha,
        "numero_serie": numero_serie,
    }

mostrar_logo()
require_login("finalizados")
st.title("Albaranes Finalizados")

conn = get_conn()
cur = conn.cursor()

empresa_filtro = st.text_input("Filtrar por empresa")
nombre_filtro = st.text_input("Filtrar por nombre")
estado_filtro = st.selectbox("Estado", ["todos", "entrada", "procesando", "finalizado"])
buscar_historial = bool(empresa_filtro.strip() or nombre_filtro.strip())

query = "SELECT * FROM albaranes WHERE 1=1"
params = []

if empresa_filtro:
    query += " AND empresa LIKE ?"
    params.append(f"%{empresa_filtro}%")

if nombre_filtro:
    query += " AND nombre LIKE ?"
    params.append(f"%{nombre_filtro}%")

if estado_filtro != "todos":
    query += " AND estado = ?"
    params.append(estado_filtro)

cur.execute(query, params)
resultados = cur.fetchall()

st.caption("Mostrando todos los albaranes guardados. Puedes filtrar por empresa, nombre o estado.")

for albaran in resultados:
    id_, nombre, empresa, solicitado_por, materiales, comentario, envio_recogida, estado, obs, _msg_final, fecha, foto_preparacion, numero_serie = albaran

    with st.expander(f"#{id_} - {nombre} ({empresa}) [{estado}]"):
        st.write(f"Fecha: {fecha}")
        st.write(f"Número de serie / código Zebra: {numero_serie or 'No leído'}")
        st.write(f"Materiales:\n{materiales}")
        st.write(f"Comentario: {comentario}")
        st.write(f"Entrega: {envio_recogida}")
        st.write(f"Observaciones: {obs}")

        if foto_preparacion:
            ruta_foto = os.path.join(os.path.dirname(os.path.dirname(__file__)), foto_preparacion)
            if os.path.isfile(ruta_foto):
                st.subheader("Foto de la preparación")
                st.image(ruta_foto, caption="Preparación del material", width=400)
                with open(ruta_foto, "rb") as archivo_foto:
                    st.download_button(
                        "Descargar foto de la preparación",
                        data=archivo_foto.read(),
                        file_name=os.path.basename(ruta_foto),
                        mime="image/jpeg",
                        key=f"descargar_foto_preparacion_{id_}",
                    )

        _, datos = datos_excel(albaran)
        st.download_button(
            label="Descargar Excel",
            data=excel_albaran(datos, id_),
            file_name=f"albaran_{id_}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"descargar_excel_{id_}",
        )

        if st.button(f"Finalizar definitivamente #{id_}"):
            if estado != "procesando":
                st.error("Este albarán debe pasar primero por Procesando.")
                continue

            cur.execute(
                "UPDATE albaranes SET estado='finalizado' WHERE id=? AND estado='procesando'",
                (id_,),
            )
            if cur.rowcount != 1:
                st.error("El albarán ya no está disponible para finalizarse.")
                continue
            conn.commit()

            for linea in materiales.split("\n"):
                linea = linea.strip()
                if not linea:
                    continue

                material_nombre = linea
                unidades = ""

                if " - " in linea:
                    material_nombre, unidades_texto = linea.rsplit(" - ", 1)
                    unidades = unidades_texto.replace("unidades", "").strip()

                guardar_albaran_finalizado(
                    fecha=fecha,
                    nombre=nombre,
                    empresa=empresa,
                    solicitado_por=solicitado_por,
                    material=material_nombre,
                    unidades=unidades,
                )

            st.success("Albarán marcado como finalizado")

# ---------------------------------------------------------
# DESCARGA DE ARCHIVOS XLSX ORDENADOS POR FECHA
# ---------------------------------------------------------

st.header("Descargar albaranes finalizados")

cur.execute(
    "SELECT * FROM albaranes WHERE estado = 'finalizado' ORDER BY fecha DESC"
)
albaranes_finalizados = cur.fetchall()

if not albaranes_finalizados:
    st.write("No hay albaranes finalizados para descargar.")
else:
    for albaran in albaranes_finalizados:
        id_, datos = datos_excel(albaran)
        file_name = f"albaran_{id_}.xlsx"
        st.download_button(
            label=f"Descargar {file_name} ({datos['fecha']})",
            data=excel_albaran(datos, id_),
            file_name=file_name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"descargar_archivo_{file_name}",
        )
        st.markdown("---")


