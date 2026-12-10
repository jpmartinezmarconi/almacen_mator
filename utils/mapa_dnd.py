import os

import streamlit.components.v1 as components

# Debe declararse en un modulo importable: las paginas se ejecutan con exec y
# Streamlit no encuentra su modulo.
mapa_dnd = components.declare_component(
    "mapa_dnd",
    path=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "components",
        "mapa_dnd",
    ),
)
