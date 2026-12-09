import os
from io import BytesIO

import streamlit as st
from PIL import Image, ImageOps
from utils.auth import require_login
from utils.branding import mostrar_logo
from utils.db import get_conn

mostrar_logo()
require_login("procesando")
st.title("Procesando Albaranes")

conn = get_conn()
cur = conn.cursor()
MAX_ALBARANES_PROCESANDO = 20

cur.execute("SELECT * FROM albaranes WHERE estado='entrada'")
pendientes = cur.fetchall()
cur.execute("SELECT COUNT(*) FROM albaranes WHERE estado='procesando'")
albaranes_en_proceso = cur.fetchone()[0]

st.subheader("Albaranes pendientes")
st.caption(f"Albaranes en procesando: {albaranes_en_proceso}/{MAX_ALBARANES_PROCESANDO}")

if albaranes_en_proceso >= MAX_ALBARANES_PROCESANDO:
    st.warning("Se ha alcanzado el máximo de 20 albaranes en procesando. Finaliza alguno antes de añadir otro.")

for albaran in pendientes:
    id_, nombre, empresa, solicitado_por, materiales, comentario, envio_recogida, estado, obs, _msg_final, fecha, foto_preparacion, numero_serie = albaran

    with st.expander(f"Albarán #{id_} - {nombre}"):
        st.write(f"Empresa: {empresa}")
        st.write(f"Solicitado por: {solicitado_por}")
        st.write(f"Materiales:\n{materiales}")
        st.write(f"Comentario: {comentario}")
        st.write(f"Entrega: {envio_recogida}")

        st.subheader("Observaciones internas")
        nuevas_obs = st.text_area("Añadir observaciones", value=obs, key=f"observaciones_{id_}")

        st.subheader("Lectura de código de barras")
        codigo = st.text_input("Escanea el código aquí (lector Zebra)", key=f"codigo_{id_}")
        st.write(f"Código leído: {codigo or numero_serie or 'Pendiente'}")

        foto_key = f"foto_bytes_{id_}"
        camara_key = f"camara_activa_{id_}"
        if foto_key in st.session_state:
            st.image(st.session_state[foto_key], caption="Foto de preparación", width=240)
            if st.button("Borrar foto y hacer otra", key=f"borrar_foto_{id_}"):
                del st.session_state[foto_key]
                st.session_state[camara_key] = True
                st.rerun()
        elif st.session_state.get(camara_key):
            imagen = st.camera_input("Foto de preparación", key=f"imagen_{id_}")
            if imagen is not None:
                st.session_state[foto_key] = imagen.getvalue()
                st.session_state[camara_key] = False
                st.rerun()
            if st.button("Cancelar cámara", key=f"cancelar_camara_{id_}"):
                st.session_state[camara_key] = False
                st.rerun()
        elif st.button("Activar cámara (foto opcional)", key=f"activar_camara_{id_}"):
            st.session_state[camara_key] = True
            st.rerun()
        imagen_bytes = st.session_state.get(foto_key)

        if st.button(f"Marcar como procesado #{id_}", key=f"procesar_{id_}"):
            if albaranes_en_proceso >= MAX_ALBARANES_PROCESANDO:
                st.error("No puedes tener más de 20 albaranes en procesando a la vez.")
                continue
            ruta_foto = None
            if imagen_bytes is not None:
                ruta_foto = os.path.join("data", f"albaran_{id_}_preparacion.jpg")
                ruta_foto_completa = os.path.join(os.path.dirname(os.path.dirname(__file__)), ruta_foto)
                imagen_preparada = ImageOps.exif_transpose(Image.open(BytesIO(imagen_bytes)))
                if imagen_preparada.mode != "RGB":
                    imagen_preparada = imagen_preparada.convert("RGB")
                with open(ruta_foto_completa, "wb") as archivo_foto:
                    imagen_preparada.save(archivo_foto, format="JPEG", quality=95, subsampling=0, optimize=True)

            cur.execute("""
                UPDATE albaranes SET estado='procesando', observaciones=?, foto_preparacion=?, numero_serie=?
                WHERE id=?
            """, (nuevas_obs, ruta_foto, codigo.strip(), id_))
            conn.commit()
            st.success("Albarán actualizado")
