import os
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st
from utils.branding import mostrar_logo
from utils.db import get_conn
from utils.csv_storage import guardar_albaran_finalizado
from utils.excel import excel_albaran, leer_ubicaciones_excel

mostrar_logo()
st.title("Albaranes Finalizados")

conn = get_conn()
cur = conn.cursor()

empresa_filtro = st.text_input("Filtrar por empresa")
nombre_filtro = st.text_input("Filtrar por nombre")
estado_filtro = st.selectbox("Estado", ["todos", "entrada", "procesando", "finalizado", "cancelado"])
buscar_historial = bool(empresa_filtro.strip() or nombre_filtro.strip())
fecha_hoy = datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()

query = (
    "SELECT id, nombre, empresa, telefono, email, direccion_envio, solicitado_por, "
    "materiales, comentario, "
    "envio_recogida, estado, observaciones, mensaje_final, fecha, "
    "foto_preparacion FROM albaranes WHERE substr(fecha, 1, 10) = ?"
)
params = [fecha_hoy]

if empresa_filtro:
    query += " AND empresa LIKE ?"
    params.append(f"%{empresa_filtro}%")

if nombre_filtro:
    query += " AND nombre LIKE ?"
    params.append(f"%{nombre_filtro}%")

if estado_filtro != "todos":
    query += " AND estado = ?"
    params.append(estado_filtro)

query += " ORDER BY fecha DESC, id DESC"
cur.execute(query, params)
resultados = cur.fetchall()

st.caption("Mostrando todos los albaranes de hoy, desde las 00:00 hasta las 23:59. Puedes filtrar por empresa, nombre o estado.")

for albaran in resultados:
    (
        id_, nombre, empresa, telefono, email, direccion_envio, solicitado_por,
        materiales, comentario, envio_recogida, estado, obs, msg_final, fecha,
        foto_preparacion,
    ) = albaran

    with st.expander(f"#{id_} - {nombre} ({empresa}) [{estado}]"):
        st.write(f"Fecha: {fecha}")
        st.write(f"Teléfono: {telefono or ''}")
        st.write(f"Email: {email or ''}")
        st.write(f"Dirección de envío: {direccion_envio or ''}")
        st.write(f"Materiales:\n{materiales}")
        st.write(f"Comentario: {comentario}")
        st.write(f"Entrega: {envio_recogida}")
        st.write(f"Observaciones: {obs}")
        st.write(f"Mensaje final: {msg_final}")

        if foto_preparacion:
            ruta_foto = os.path.join(os.path.dirname(os.path.dirname(__file__)), foto_preparacion)
            if os.path.isfile(ruta_foto):
                st.subheader("Foto de la preparación")
                st.image(ruta_foto, caption="Preparación del material", width=500)
                with open(ruta_foto, "rb") as archivo_foto:
                    st.download_button(
                        "Descargar foto de la preparación",
                        data=archivo_foto.read(),
                        file_name=os.path.basename(ruta_foto),
                        mime="image/jpeg",
                        key=f"descargar_foto_preparacion_{id_}",
                    )

        ruta_excel = f"data/albaran_{id_}.xlsx"
        datos_excel = {
            "nombre": nombre,
            "empresa": empresa,
            "telefono": telefono,
            "email": email,
            "direccion_envio": direccion_envio,
            "solicitado_por": solicitado_por,
            "materiales": materiales,
            "comentario": comentario,
            "envio_recogida": envio_recogida,
            "estado": estado,
            "observaciones": obs,
            "mensaje_final": msg_final,
            "fecha": fecha,
            "ubicaciones": leer_ubicaciones_excel(ruta_excel) if os.path.isfile(ruta_excel) else None,
        }
        st.download_button(
            label="Descargar Excel",
            data=excel_albaran(datos_excel, id_),
            file_name=f"albaran_{id_}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"descargar_excel_{id_}",
        )

        if estado != "cancelado" and st.button(f"Finalizar definitivamente #{id_}"):
            cur.execute(
                "UPDATE albaranes SET estado='finalizado' WHERE id=? AND estado!='cancelado'",
                (id_,),
            )
            conn.commit()
            if cur.rowcount != 1:
                st.error("El albarán ya está cancelado y no se puede finalizar.")
                continue

            try:
                for linea in (materiales or "").split("\n"):
                    linea = linea.strip()
                    if not linea:
                        continue

                    material_nombre = linea
                    unidades = ""

                    if " - " in linea:
                        material_nombre, unidades_texto = linea.rsplit(" - ", 1)
                        unidades = unidades_texto.replace("unidades", "").strip()

                    guardar_albaran_finalizado(
                        albaran_id=id_,
                        fecha=fecha,
                        nombre=nombre,
                        empresa=empresa,
                        solicitado_por=solicitado_por,
                        material=material_nombre,
                        unidades=unidades,
                    )
            except OSError as error:
                st.warning(f"Albarán finalizado, pero no se pudo guardar el CSV: {error}")

            st.success("Albarán marcado como finalizado")
