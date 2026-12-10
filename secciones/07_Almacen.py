import io
import os
import re
import unicodedata

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from utils.almacen import (
    ajustar_stock,
    buscar_stock_materiales,
    corregir_sin_sitio,
    demanda_albaranes,
    desactivar_secciones,
    guardar_seccion,
    listar_almacenes,
    listar_secciones,
    listar_sin_sitio,
    listar_stock_ubicaciones,
    listar_ubicaciones_por_secciones,
    migrar_ubicaciones_estanteria,
    mover_stock,
    obtener_detalle_ubicacion,
    obtener_movimientos,
    registrar_movimiento,
    SECCIONES_SPOTCOOLER,
    resumen_almacen,
    transferir_material,
    ubicar_sin_sitio,
)
from utils.branding import mostrar_logo
from utils.db import init_db
from utils.inventario_exportacion import (
    crear_excel_inventario,
    crear_html_impresion_inventario,
    preparar_inventario,
)
from utils.mapa_almacen import crear_html_mapa
from utils.mapa_dnd import mapa_dnd


mostrar_logo()

init_db()
try:
    migrar_ubicaciones_estanteria()
except ValueError as error:
    st.error(str(error))
    st.stop()
st.title("Almacen Virtual")

st.caption(
    "Selecciona una nave, crea secciones con su capacidad en palets y registra "
    "existencias o traslados. Las unidades guardadas en huecos de estanteria que "
    "no cuentan como espacios de palet pueden registrarse con 0 espacios ocupados."
)

consulta_material = st.text_input(
    "Buscar materiales en todo el almacén virtual",
    placeholder="Escribe parte del nombre o el código del material",
    key="buscar_material_almacen_virtual",
)
if consulta_material.strip():
    resultados_busqueda = buscar_stock_materiales(consulta_material)
    if resultados_busqueda:
        df_busqueda = pd.DataFrame(
            resultados_busqueda,
            columns=[
                "Almacen",
                "Seccion",
                "Ubicacion",
                "Material",
                "Codigo",
                "Palets",
                "Unidades por palet",
                "Unidades sueltas",
                "Espacios por palet",
            ],
        )
        df_busqueda["Unidades disponibles"] = (
            df_busqueda["Palets"] * df_busqueda["Unidades por palet"]
            + df_busqueda["Unidades sueltas"]
        )
        df_busqueda["Espacios ocupados"] = (
            df_busqueda["Palets"]
            + (
                df_busqueda["Unidades sueltas"]
                + df_busqueda["Unidades por palet"]
                - 1
            )
            // df_busqueda["Unidades por palet"]
        ) * df_busqueda["Espacios por palet"]
        df_busqueda = (
            df_busqueda.groupby(
                ["Almacen", "Seccion", "Material", "Codigo"],
                as_index=False,
                sort=False,
            )
            .agg(
                Ubicaciones=("Ubicacion", lambda valores: ", ".join(sorted(set(valores)))),
                **{"Unidades disponibles": ("Unidades disponibles", "sum")},
                **{"Espacios ocupados": ("Espacios ocupados", "sum")},
            )
        )
        st.dataframe(df_busqueda, use_container_width=True, hide_index=True)
    else:
        st.info("No se encontraron materiales que coincidan en el almacén virtual.")

almacenes = listar_almacenes()
almacen_id = st.selectbox(
    "Almacen",
    options=[fila[0] for fila in almacenes],
    format_func=lambda seleccionado: next(
        fila[1] for fila in almacenes if fila[0] == seleccionado
    ),
    key="almacen_seleccionado",
)

with st.expander("Descargar o imprimir inventario"):
    seleccion_inventario = st.selectbox(
        "Inventario",
        options=[None] + [fila[0] for fila in almacenes],
        format_func=lambda seleccionado: (
            "Todas las naves" if seleccionado is None else next(
                fila[1] for fila in almacenes if fila[0] == seleccionado
            )
        ),
        key="inventario_exportacion",
    )
    almacenes_inventario = [
        fila for fila in almacenes
        if seleccion_inventario is None or fila[0] == seleccion_inventario
    ]
    titulo_inventario = (
        "Todas las naves" if seleccion_inventario is None else almacenes_inventario[0][1]
    )
    resumen_inventario, detalle_inventario = preparar_inventario(
        almacenes_inventario, listar_stock_ubicaciones
    )
    if not detalle_inventario:
        st.info("No hay existencias en el inventario seleccionado.")
    st.caption(
        "El informe incluye un resumen por material y codigo y el detalle por ubicacion. "
        "El Excel tambien esta preparado para imprimir."
    )
    nombre_archivo = (
        "inventario_todas_las_naves.xlsx" if seleccion_inventario is None
        else f"inventario_nave_{seleccion_inventario}.xlsx"
    )
    st.download_button(
        "Descargar inventario Excel",
        crear_excel_inventario(titulo_inventario, resumen_inventario, detalle_inventario),
        nombre_archivo,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="descargar_inventario",
    )
    components.html(
        crear_html_impresion_inventario(
            titulo_inventario, resumen_inventario, detalle_inventario
        ),
        height=60,
    )


def formato_numero(valor):
    return f"{int(valor):,}".replace(",", ".")


def etiqueta_ubicacion(codigo, nombre_seccion):
    if clave_ubicacion(nombre_seccion) in ("ESTA", "ESTB"):
        return codigo
    return f"{codigo} ({nombre_seccion})"


def filas_a_dataframe(filas, columnas):
    return pd.DataFrame(filas, columns=columnas) if filas else pd.DataFrame(columns=columnas)


def clave_ubicacion(valor):
    return re.sub(r"[^A-Z0-9]", "", str(valor).strip().upper())


def es_nivel_estanteria(valor):
    return re.fullmatch(r"EST[AB][1-4]", clave_ubicacion(valor)) is not None


def mapa_importacion_ubicaciones(secciones, ubicaciones_por_seccion):
    ubicaciones = {}
    for seccion in secciones:
        espacios = ubicaciones_por_seccion.get(seccion[0], [])
        for ubicacion in espacios:
            ubicaciones[clave_ubicacion(ubicacion[1])] = ubicacion[0]
        if espacios:
            aliases = [seccion[1]]
            if seccion[2]:
                aliases.append(f"{seccion[2]} {seccion[1]}")
            for alias in aliases:
                ubicaciones.setdefault(clave_ubicacion(alias), espacios[0][0])
    return ubicaciones


capacidad_total, palets_ocupados = resumen_almacen(almacen_id)
capacidad_sin_spotcoolers, ocupados_sin_spotcoolers = resumen_almacen(
    almacen_id,
    SECCIONES_SPOTCOOLER,
)
porcentaje = (palets_ocupados / capacidad_total * 100) if capacidad_total else 0
metricas = st.columns(4)
metricas[0].metric("Capacidad total", f"{formato_numero(capacidad_total)} espacios")
metricas[1].metric("Espacios ocupados", formato_numero(palets_ocupados))
metricas[2].metric("Espacios libres", formato_numero(max(capacidad_total - palets_ocupados, 0)))
metricas[3].metric("Ocupacion", f"{porcentaje:.1f}%")
metricas_sin_spotcoolers = st.columns(2)
metricas_sin_spotcoolers[0].metric(
    "Espacios ocupados sin los Spotcoolers",
    formato_numero(ocupados_sin_spotcoolers),
)
metricas_sin_spotcoolers[1].metric(
    "Espacios libres sin los Spotcoolers",
    formato_numero(max(capacidad_sin_spotcoolers - ocupados_sin_spotcoolers, 0)),
)
st.progress(min(porcentaje / 100, 1.0), text=f"Ocupacion global: {porcentaje:.1f}%")

secciones = listar_secciones(almacen_id)
ubicaciones_por_seccion = listar_ubicaciones_por_secciones(
    seccion[0] for seccion in secciones
)


pestanas = st.tabs(
    [
        "Mapa de ocupacion",
        "Movimientos",
        "Configuracion",
        "Importar Excel",
        "Pedidos",
        "Traslados entre naves",
    ]
)
if not secciones:
    st.info(
        f"{next(fila[1] for fila in almacenes if fila[0] == almacen_id)} esta vacia. "
        "Ve a Configuracion para crear tu primera seccion."
    )

with pestanas[0]:
    st.subheader("Mapa de ocupacion del almacen")
    nombre_almacen = next(fila[1] for fila in almacenes if fila[0] == almacen_id)
    if nombre_almacen.strip().casefold() != "nave 1":
        st.info("El plano disponible corresponde a Nave 1. Selecciona esa nave para consultar el mapa.")
    else:
        ruta_mapa = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets",
            "mapa_nave1.xlsx",
        )
        stock_mapa = listar_stock_ubicaciones(almacen_id, incluir_id=True)
        mapa_html, secciones_sin_mapa = crear_html_mapa(
            ruta_mapa,
            secciones,
            ubicaciones_por_seccion,
            stock_mapa,
            sin_sitio=listar_sin_sitio(almacen_id),
            interactivo=True,
        )
        st.caption(
            "Arrastra un material de la lista inferior hasta una ubicacion del plano para moverlo, "
            "o sueltalo en la zona 'Sin sitio' para dejarlo sin ubicacion mientras decides donde ponerlo. "
            "Haz clic en una ubicacion del plano para abrir su contenido."
        )
        mensaje_mapa = st.session_state.pop("mapa_dnd_mensaje", None)
        if mensaje_mapa:
            getattr(st, mensaje_mapa[0])(mensaje_mapa[1])
        pendiente_llevar = st.session_state.get("mapa_dnd_llevar")
        fila_llevar = next(
            (fila for fila in stock_mapa if fila[9] == pendiente_llevar), None
        )
        if pendiente_llevar and fila_llevar is None:
            st.session_state.pop("mapa_dnd_llevar")
        if fila_llevar is not None:
            with st.form("llevar_sin_sitio"):
                st.markdown(
                    f"**Llevar a sin sitio:** {fila_llevar[3]} en {fila_llevar[1]} "
                    f"({fila_llevar[5]} palets x {fila_llevar[6]} + {fila_llevar[7]} sueltas)"
                )
                col_p, col_s = st.columns(2)
                palets_llevar = col_p.number_input(
                    "Palets a llevar", min_value=0, max_value=int(fila_llevar[5]),
                    step=1, value=int(fila_llevar[5]),
                )
                sueltas_llevar = col_s.number_input(
                    "Unidades sueltas a llevar", min_value=0, step=1,
                    value=int(fila_llevar[7]),
                )
                confirmar, cancelar = st.columns(2)
                aceptar = confirmar.form_submit_button("Llevar a sin sitio", type="primary")
                anular = cancelar.form_submit_button("Cancelar")
            if anular:
                st.session_state.pop("mapa_dnd_llevar")
                st.rerun()
            if aceptar:
                try:
                    mover_stock(
                        fila_llevar[9], [], almacen_id, palets_llevar, sueltas_llevar
                    )
                    st.session_state["mapa_dnd_mensaje"] = (
                        "success",
                        "Material dejado sin sitio.",
                    )
                    st.session_state.pop("mapa_dnd_llevar")
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        accion = mapa_dnd(html=mapa_html, alto=860, key="mapa_dnd", default=None)
        if accion and accion.get("nonce") != st.session_state.get("mapa_dnd_ultimo"):
            st.session_state["mapa_dnd_ultimo"] = accion.get("nonce")
            if accion["origen"] == "stock" and accion["destino"] == "sin_sitio":
                st.session_state["mapa_dnd_llevar"] = int(accion["id"])
                st.rerun()
            destinos = (
                []
                if accion["destino"] == "sin_sitio"
                else [int(valor) for valor in str(accion["destino"]).split(",") if valor]
            )
            try:
                if accion["destino"] != "sin_sitio" and not destinos:
                    raise ValueError("Esa zona del plano no tiene ubicaciones activas.")
                if accion["origen"] == "stock":
                    lugar = mover_stock(int(accion["id"]), destinos, almacen_id)
                else:
                    lugar = ubicar_sin_sitio(int(accion["id"]), destinos, almacen_id)
                st.session_state["mapa_dnd_mensaje"] = (
                    "success",
                    f"Material movido a {lugar}." if lugar else "Material dejado sin sitio.",
                )
            except ValueError as error:
                st.session_state["mapa_dnd_mensaje"] = ("error", str(error))
            st.rerun()

        pendientes = listar_sin_sitio(almacen_id)
        if pendientes:
            with st.expander(f"Colocar material sin sitio ({len(pendientes)})", expanded=True):
                opciones_ubicacion = [
                    (ubicacion[0], ubicacion[1], float(ubicacion[9] or 0), ubicacion[4])
                    for seccion in secciones
                    for ubicacion in ubicaciones_por_seccion.get(seccion[0], [])
                ]
                opciones_ubicacion.sort(key=lambda opcion: (opcion[2] > 0, opcion[1]))
                indice_pendiente = st.selectbox(
                    "Material pendiente",
                    options=range(len(pendientes)),
                    format_func=lambda i: (
                        f"{pendientes[i][1]}"
                        + (f" ({pendientes[i][2]})" if pendientes[i][2] else "")
                        + f" - {pendientes[i][3]} palets, {pendientes[i][5]} sueltas"
                    ),
                    key="sin_sitio_pendiente",
                )
                pendiente = pendientes[indice_pendiente]
                with st.form(f"corregir_sin_sitio_{pendiente[0]}"):
                    st.caption("Corregir existencias antes de colocarlo (0 palets y 0 sueltas lo elimina).")
                    c1, c2, c3, c4 = st.columns(4)
                    nuevos_palets = c1.number_input("Palets", min_value=0, step=1, value=int(pendiente[3]))
                    nuevas_upp = c2.number_input(
                        "Unidades por palet", min_value=1, step=1, value=int(pendiente[4])
                    )
                    nuevas_sueltas = c3.number_input(
                        "Unidades sueltas", min_value=0, step=1, value=int(pendiente[5])
                    )
                    nuevos_espacios = c4.number_input(
                        "Espacios por palet", min_value=0, step=1, value=int(pendiente[6])
                    )
                    if st.form_submit_button("Guardar correccion"):
                        try:
                            corregir_sin_sitio(
                                pendiente[0],
                                almacen_id,
                                nuevos_palets,
                                nuevas_upp,
                                nuevas_sueltas,
                                nuevos_espacios,
                            )
                            st.session_state["mapa_dnd_mensaje"] = (
                                "success",
                                "Existencias del material sin sitio corregidas.",
                            )
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
                destino_manual = st.selectbox(
                    "Ubicacion destino (las vacias aparecen primero)",
                    options=[opcion[0] for opcion in opciones_ubicacion],
                    format_func=lambda ubicacion_id: next(
                        f"{opcion[1]} - {'vacia' if opcion[2] == 0 else 'ocupada'} "
                        f"({opcion[2]:g}/{opcion[3]})"
                        for opcion in opciones_ubicacion
                        if opcion[0] == ubicacion_id
                    ),
                    key="sin_sitio_destino",
                ) if opciones_ubicacion else None
                if st.button("Colocar en la ubicacion elegida", disabled=destino_manual is None):
                    try:
                        lugar = ubicar_sin_sitio(
                            pendientes[indice_pendiente][0], [destino_manual], almacen_id
                        )
                        st.session_state["mapa_dnd_mensaje"] = (
                            "success",
                            f"Material colocado en {lugar}.",
                        )
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))
        if secciones_sin_mapa:
            st.warning(
                "Estas secciones no tienen una ubicacion equivalente en el plano y no aparecen "
                "coloreadas: " + ", ".join(secciones_sin_mapa)
            )

with pestanas[1]:
    if not secciones:
        st.info("Crea primero una seccion y sus espacios.")
    else:
        ubicaciones_totales = []
        for seccion in secciones:
            for ubicacion in ubicaciones_por_seccion.get(seccion[0], []):
                ubicaciones_totales.append((ubicacion[1], ubicacion[0], seccion[1]))
        ubicaciones_totales.sort()
        ubicacion_labels = [
            etiqueta_ubicacion(codigo, seccion)
            for codigo, _id, seccion in ubicaciones_totales
        ]
        seleccion = st.selectbox("Espacio", ubicacion_labels, key="movimiento_ubicacion")
        ubicacion_id = ubicaciones_totales[ubicacion_labels.index(seleccion)][1]
        detalle = obtener_detalle_ubicacion(ubicacion_id)
        if detalle:
            st.dataframe(
                filas_a_dataframe(
                    detalle,
                    [
                        "ID",
                        "Material",
                        "Codigo",
                        "Palets",
                        "Unidades por palet",
                        "Unidades sueltas",
                        "Actualizado",
                        "Espacios por palet",
                    ],
                ).drop(columns=["ID"]),
                use_container_width=True,
                hide_index=True,
            )

        pedidos = demanda_albaranes()
        opciones_pedido = [0] + [pedido["albaran_id"] for pedido in pedidos]
        with st.form("formulario_movimiento", clear_on_submit=True):
            tipo = st.radio("Tipo de movimiento", ["entrada", "salida"], horizontal=True)
            material = st.text_input("Material")
            codigo_material = st.text_input("Codigo de material (opcional)")
            col1, col2, col3, col4 = st.columns(4)
            palets = col1.number_input("Palets", min_value=0, step=1, value=0)
            unidades_por_palet = col2.number_input("Unidades por palet", min_value=1, step=1, value=1)
            unidades_sueltas = col3.number_input(
                "Unidades sueltas",
                min_value=0,
                step=1,
                value=0,
                help="Para guardar unidades en huecos de estanteria, pon aqui la cantidad y deja Palets en 0.",
            )
            st.caption(
                "Para unidades en huecos de estanteria que no equivalen a espacios de palet, "
                "indica 0 en espacios ocupados por palet."
            )
            espacios_por_palet = (
                col4.number_input(
                    "Espacios ocupados por palet",
                    min_value=0,
                    step=1,
                    value=1,
                    help="Usa 0 para unidades almacenadas en estanteria sin ocupar plazas de palet.",
                )
                if tipo == "entrada"
                else 1
            )
            referencia = st.text_input("Referencia o nota")
            albaran_id = st.selectbox(
                "Vincular albaran (opcional)",
                opciones_pedido,
                format_func=lambda valor: "Sin vincular" if valor == 0 else f"Albaran #{valor}",
            )
            guardar_movimiento = st.form_submit_button("Registrar movimiento", type="primary")
        if guardar_movimiento:
            try:
                registrar_movimiento(
                    tipo,
                    ubicacion_id,
                    material,
                    codigo_material,
                    palets,
                    unidades_por_palet,
                    unidades_sueltas,
                    referencia,
                    albaran_id or None,
                    espacios_por_palet,
                )
                st.success("Movimiento registrado y ocupacion actualizada.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))

        st.subheader("Corregir existencias")
        stock_para_ajuste = listar_stock_ubicaciones(almacen_id)
        if not stock_para_ajuste:
            st.info("Esta nave aun no tiene materiales para corregir.")
        else:
            indice_stock_ajuste = st.selectbox(
                "Material que quieres corregir",
                options=range(len(stock_para_ajuste)),
                format_func=lambda indice: (
                    f"{stock_para_ajuste[indice][3]}"
                    f"{' (' + stock_para_ajuste[indice][4] + ')' if stock_para_ajuste[indice][4] else ''}"
                    f" | {etiqueta_ubicacion(stock_para_ajuste[indice][2], stock_para_ajuste[indice][1])}"
                    f" | {stock_para_ajuste[indice][5]} palets x "
                    f"{stock_para_ajuste[indice][6]} + {stock_para_ajuste[indice][7]} sueltas"
                    f" | {stock_para_ajuste[indice][8]} espacios/palet"
                ),
                key="stock_a_corregir",
            )
            stock_seleccionado = stock_para_ajuste[indice_stock_ajuste]
            with st.form("formulario_ajuste_stock"):
                st.caption(
                    "Indica las cantidades correctas finales. Si pones 0 palets y "
                    "0 unidades sueltas, se quitaran las existencias de este material."
                )
                cantidad_palets_corregida = st.number_input(
                    "Palets correctos",
                    min_value=0,
                    step=1,
                    value=int(stock_seleccionado[5]),
                )
                unidades_por_palet_corregidas = st.number_input(
                    "Unidades correctas por palet",
                    min_value=1,
                    step=1,
                    value=int(stock_seleccionado[6]),
                )
                unidades_sueltas_corregidas = st.number_input(
                    "Unidades sueltas correctas",
                    min_value=0,
                    step=1,
                    value=int(stock_seleccionado[7]),
                )
                espacios_por_palet_corregidos = st.number_input(
                    "Espacios ocupados por palet",
                    min_value=0,
                    step=1,
                    value=int(stock_seleccionado[8]),
                    help="Usa 0 si las unidades estan en huecos de estanteria y no ocupan plazas de palet.",
                )
                guardar_ajuste = st.form_submit_button(
                    "Guardar cantidades corregidas", type="primary"
                )
            if guardar_ajuste:
                try:
                    ajustar_stock(
                        stock_seleccionado[0],
                        almacen_id,
                        stock_seleccionado[3],
                        stock_seleccionado[4],
                        cantidad_palets_corregida,
                        unidades_por_palet_corregidas,
                        unidades_sueltas_corregidas,
                        espacios_por_palet_corregidos,
                    )
                    st.success("Existencias corregidas; el cambio queda anotado en el historial.")
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

        movimientos = obtener_movimientos(almacen_id)
        if movimientos:
            st.subheader("Ultimos movimientos")
            st.dataframe(
                filas_a_dataframe(
                    movimientos,
                    ["Fecha", "Tipo", "Ubicacion", "Material", "Palets", "Unidades por palet", "Unidades sueltas", "Referencia"],
                ),
                use_container_width=True,
                hide_index=True,
            )

with pestanas[2]:
    opciones_config = {"Nueva seccion": None}
    opciones_config.update({seccion[1]: seccion for seccion in secciones})
    seleccion_config = st.selectbox("Seccion a editar", list(opciones_config), key="seccion_config")
    seleccionada = opciones_config[seleccion_config]
    valores = seleccionada or (None, "", "", 1, 1, 2.5, 1.2, 1.2, 1, 1)
    with st.form("formulario_seccion"):
        nombre = st.text_input("Nombre", value=valores[1])
        descripcion = st.text_input("Descripcion", value=valores[2] or "")
        nivel_estanteria = es_nivel_estanteria(nombre)
        capacidad_palets = st.number_input(
            "Capacidad de la seccion (espacios de palet)",
            min_value=1,
            step=1,
            value=(
                8
                if clave_ubicacion(nombre) in ("ESTA", "ESTB")
                else 2
                if nivel_estanteria
                else int(valores[8])
            ),
            disabled=clave_ubicacion(nombre) in ("ESTA", "ESTB") or nivel_estanteria,
            help=(
                "EST A y EST B tienen cuatro niveles con capacidad de dos palets cada uno."
                if clave_ubicacion(nombre) in ("ESTA", "ESTB")
                else "Cada nivel individual de estantería admite 2 palets."
                if nivel_estanteria
                else None
            ),
        )
        with st.expander("Dimensiones (opcional)"):
            alto_m = st.number_input("Alto (m)", min_value=0.1, step=0.1, value=float(valores[5]))
            ancho_m = st.number_input("Ancho (m)", min_value=0.1, step=0.1, value=float(valores[6]))
            fondo_m = st.number_input("Fondo (m)", min_value=0.1, step=0.1, value=float(valores[7]))
        guardar_config = st.form_submit_button("Guardar seccion", type="primary")
    if guardar_config:
        try:
            capacidad_total = (
                8
                if clave_ubicacion(nombre) in ("ESTA", "ESTB")
                else 2
                if nivel_estanteria
                else int(capacidad_palets)
            )
            guardar_seccion(
                nombre,
                descripcion,
                4 if clave_ubicacion(nombre) in ("ESTA", "ESTB") else 1,
                1,
                float(alto_m),
                float(ancho_m),
                float(fondo_m),
                int(capacidad_palets),
                valores[0],
                almacen_id,
            )
            st.success(
                f"Seccion guardada con capacidad para {capacidad_total} espacios de palet."
            )
            st.rerun()
        except ValueError as error:
            st.error(str(error))
        except Exception as error:
            st.error(f"No se pudo guardar la seccion: {error}")
    with st.form("formulario_desactivar_secciones"):
        secciones_a_desactivar = st.multiselect(
            "Secciones a desactivar",
            options=[seccion[0] for seccion in secciones],
            format_func=lambda seccion_id: next(
                seccion[1] for seccion in secciones if seccion[0] == seccion_id
            ),
        )
        desactivar = st.form_submit_button("Desactivar secciones", type="secondary")
    if desactivar:
        if not secciones_a_desactivar:
            st.error("Selecciona al menos una seccion.")
        else:
            try:
                cantidad = desactivar_secciones(secciones_a_desactivar)
                st.success(f"Se desactivaron {cantidad} secciones de esta nave. El historial se conserva.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))

with pestanas[3]:
    st.subheader("Importar movimientos desde Excel o CSV")
    st.caption(
        "Columnas: ubicacion, material, palets, unidades_por_palet, unidades_sueltas, "
        "espacios_por_palet, tipo_movimiento, codigo_material, referencia y albaran_id. "
        "Usa espacios_por_palet=0 para unidades en huecos de estanteria."
    )
    plantilla = pd.DataFrame(
        [{
            "ubicacion": "RECEPCION-R01-C01",
            "material": "Ejemplo",
            "codigo_material": "MAT-001",
            "palets": 1,
            "unidades_por_palet": 20,
            "unidades_sueltas": 0,
            "espacios_por_palet": 1,
            "tipo_movimiento": "entrada",
            "referencia": "Inicial",
            "albaran_id": "",
        }]
    )
    st.download_button(
        "Descargar plantilla",
        plantilla.to_csv(index=False).encode("utf-8-sig"),
        "plantilla_movimientos_almacen.csv",
        "text/csv",
    )
    archivo = st.file_uploader("Selecciona un archivo", type=["xlsx", "xls", "csv"])
    if archivo:
        try:
            datos = (
                pd.read_csv(io.BytesIO(archivo.getvalue()))
                if archivo.name.lower().endswith(".csv")
                else pd.read_excel(archivo)
            )
            normalizadas = {
                unicodedata.normalize("NFKD", str(columna)).encode("ascii", "ignore").decode().lower().replace(" ", "_"): columna
                for columna in datos.columns
            }
            aliases = {
                "ubicacion": ("ubicacion", "espacio", "location"),
                "material": ("material", "producto", "descripcion"),
                "palets": ("palets", "pallets", "pallet"),
                "unidades_por_palet": ("unidades_por_palet", "unidades_palet", "cantidad_por_palet"),
                "espacios_por_palet": ("espacios_por_palet", "espacios_palet", "ocupacion_por_palet"),
                "unidades_sueltas": ("unidades_sueltas", "sueltas", "unidades"),
                "tipo_movimiento": ("tipo_movimiento", "tipo", "movimiento"),
                "codigo_material": ("codigo_material", "codigo", "sku"),
                "referencia": ("referencia", "nota", "pedido"),
                "albaran_id": ("albaran_id", "albaran"),
            }
            renombrar = {}
            for destino, nombres in aliases.items():
                encontrado = next((normalizadas[nombre] for nombre in nombres if nombre in normalizadas), None)
                if encontrado:
                    renombrar[encontrado] = destino
            datos = datos.rename(columns=renombrar)
            obligatorias = {"ubicacion", "material", "palets", "unidades_por_palet"}
            faltantes = obligatorias - set(datos.columns)
            if faltantes:
                st.error("Faltan columnas: " + ", ".join(sorted(faltantes)))
            else:
                st.dataframe(datos, use_container_width=True, hide_index=True)
                if st.button("Importar movimientos", type="primary"):
                    secciones_actualizadas = listar_secciones(almacen_id)
                    ubicaciones_actualizadas = listar_ubicaciones_por_secciones(
                        seccion[0] for seccion in secciones_actualizadas
                    )
                    ubicaciones = mapa_importacion_ubicaciones(
                        secciones_actualizadas,
                        ubicaciones_actualizadas,
                    )
                    ejemplos_ubicaciones = ", ".join(sorted(ubicaciones)[:8])
                    errores = []
                    importados = 0
                    for indice, fila in datos.fillna("").iterrows():
                        try:
                            codigo_ubicacion = str(fila["ubicacion"]).strip()
                            codigo_normalizado = clave_ubicacion(codigo_ubicacion)
                            if codigo_normalizado not in ubicaciones:
                                raise ValueError(
                                    f"ubicacion desconocida: {codigo_ubicacion}. "
                                    f"Ejemplos disponibles: {ejemplos_ubicaciones}"
                                )
                            espacios_importados = fila.get("espacios_por_palet", 1)
                            espacios_importados = (
                                int(float(espacios_importados))
                                if str(espacios_importados).strip()
                                else 1
                            )
                            registrar_movimiento(
                                str(fila.get("tipo_movimiento", "entrada") or "entrada"),
                                ubicaciones[codigo_normalizado],
                                str(fila["material"]),
                                str(fila.get("codigo_material", "")),
                                int(float(fila["palets"] or 0)),
                                int(float(fila["unidades_por_palet"] or 1)),
                                int(float(fila.get("unidades_sueltas", 0) or 0)),
                                str(fila.get("referencia", "")),
                                int(float(fila["albaran_id"])) if str(fila.get("albaran_id", "")).strip() else None,
                                espacios_importados,
                            )
                            importados += 1
                        except (ValueError, TypeError) as error:
                            errores.append(f"Fila {indice + 2}: {error}")
                    if importados:
                        st.success(f"{importados} movimientos importados correctamente.")
                    for error in errores:
                        st.error(error)
        except Exception as error:
            st.error(f"No se pudo leer el archivo: {error}")

with pestanas[4]:
    st.subheader("Demanda pendiente de albaranes")
    demanda = demanda_albaranes()
    if not demanda:
        st.info("No hay materiales pendientes en albaranes de entrada o en proceso.")
    else:
        df_demanda = pd.DataFrame(demanda)
        st.dataframe(df_demanda, use_container_width=True, hide_index=True)
        agrupada = df_demanda.groupby("material", as_index=False)["unidades"].sum()
        agrupada = agrupada.rename(columns={"unidades": "Unidades pedidas"}).sort_values("Unidades pedidas", ascending=False)
        st.subheader("Unidades pedidas por material")
        st.bar_chart(agrupada.set_index("material"))

with pestanas[5]:
    st.caption(
        "El almacen seleccionado arriba sera el origen; elige la otra nave como destino."
    )
    otros_almacenes = [fila for fila in almacenes if fila[0] != almacen_id]
    stock_origen = listar_stock_ubicaciones(almacen_id)
    if not otros_almacenes:
        st.info("No hay otra nave disponible para recibir el traslado.")
    elif not stock_origen:
        st.info("Esta nave no tiene existencias que se puedan trasladar.")
    else:
        destino_almacen_id = st.selectbox(
            "Trasladar a",
            options=[fila[0] for fila in otros_almacenes],
            format_func=lambda seleccionado: next(
                fila[1] for fila in otros_almacenes if fila[0] == seleccionado
            ),
            key="almacen_destino_traslado",
        )
        indice_stock = st.selectbox(
            "Material y ubicacion de origen",
            options=range(len(stock_origen)),
            format_func=lambda indice: (
                f"{stock_origen[indice][3]}"
                f"{' (' + stock_origen[indice][4] + ')' if stock_origen[indice][4] else ''}"
                f" | {etiqueta_ubicacion(stock_origen[indice][2], stock_origen[indice][1])}"
                f" | {stock_origen[indice][5]} palets + {stock_origen[indice][7]} sueltas"
            ),
        )
        material_origen = stock_origen[indice_stock]
        secciones_destino = listar_secciones(destino_almacen_id)
        ubicaciones_destino_por_seccion = listar_ubicaciones_por_secciones(
            seccion[0] for seccion in secciones_destino
        )
        ubicaciones_destino = [
            (ubicacion[0], ubicacion[1], seccion[1])
            for seccion in secciones_destino
            for ubicacion in ubicaciones_destino_por_seccion.get(seccion[0], [])
        ]
        if not ubicaciones_destino:
            st.info("Configura secciones y ubicaciones en la nave de destino antes de trasladar.")
        else:
            ubicacion_destino_id = st.selectbox(
                "Ubicacion de destino",
                options=[ubicacion[0] for ubicacion in ubicaciones_destino],
                format_func=lambda seleccionado: next(
                    etiqueta_ubicacion(ubicacion[1], ubicacion[2])
                    for ubicacion in ubicaciones_destino
                    if ubicacion[0] == seleccionado
                ),
            )
            st.caption(
                f"Disponible en origen: {material_origen[5]} palets de "
                f"{material_origen[6]} unidades y {material_origen[7]} unidades sueltas; "
                f"cada palet ocupa {material_origen[8]} espacios."
            )
            with st.form("formulario_traslado", clear_on_submit=True):
                palets_trasladar = st.number_input(
                    "Palets a trasladar", min_value=0, step=1, value=0
                )
                unidades_sueltas_trasladar = st.number_input(
                    "Unidades sueltas a trasladar", min_value=0, step=1, value=0
                )
                referencia_traslado = st.text_input("Referencia o nota del traslado")
                confirmar_traslado = st.form_submit_button(
                    "Trasladar material", type="primary"
                )
            if confirmar_traslado:
                try:
                    transferir_material(
                        material_origen[0],
                        ubicacion_destino_id,
                        material_origen[3],
                        material_origen[4],
                        palets_trasladar,
                        unidades_sueltas_trasladar,
                        referencia_traslado,
                    )
                    st.success("Traslado registrado y existencias actualizadas en ambas naves.")
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
