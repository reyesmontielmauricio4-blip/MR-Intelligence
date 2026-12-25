"""Clases que reconoce el rastreador y cómo se traducen desde el YOLO original (COCO)."""

# Nuestras clases (el orden importa: es el número de clase del modelo entrenado)
CLASES = ["persona", "perro", "gato", "ave", "animal", "coche", "moto", "bicicleta", "camion", "avion"]
SERES_VIVOS = {"persona", "perro", "gato", "ave", "animal"}

# Número de clase del YOLO original (COCO) -> nombre nuestro
COCO_A_NUESTRA = {
    0: "persona",
    1: "bicicleta",
    2: "coche",
    3: "moto",
    4: "avion",
    5: "camion",   # autobús
    7: "camion",
    14: "ave",
    15: "gato",
    16: "perro",
    17: "animal", 18: "animal", 19: "animal", 20: "animal",
    21: "animal", 22: "animal", 23: "animal",  # caballo, oveja, vaca, elefante, oso, cebra, jirafa
}

MODELO_PROPIO = "modelos/mi_rastreador.pt"   # lo crea entrenar.py
MODELO_BASE = "yolo11m.pt"   # v3: ya no se dibuja la silueta (cuadro verde): el modelo sin máscaras es más rápido
MODELO_BASE_SEG = "yolo11m-seg.pt"   # el de siluetas (v2), por si se quiere volver
MODELO_MAESTRO = "yolo11x-seg.pt"            # el más preciso, para pre-etiquetar (con silueta)
MODELO_ESPECIE = "yolo11m-cls.pt"            # 1000 clases de ImageNet: razas de perro, especies, tipos de coche


def nombre_clase(modelo_es_propio: bool, cls_id: int, nombres_modelo: dict):
    """Devuelve el nombre en español, o None si no es una clase que nos interese."""
    if modelo_es_propio:
        return nombres_modelo.get(cls_id)
    return COCO_A_NUESTRA.get(cls_id)


# Altura típica en metros (para estimar distancia y velocidad; es aproximado)
ALTURA_TIPICA = {"avion": 6.0, "persona": 1.70, "perro": 0.55, "gato": 0.25, "ave": 0.25, "animal": 1.2,
                 "coche": 1.5, "moto": 1.2, "bicicleta": 1.05, "camion": 3.2}

# Índices de ImageNet permitidos por clase (para decir la raza o el tipo)
def _r(a, b):
    return list(range(a, b + 1))

IMAGENET_POR_CLASE = {
    "perro": _r(151, 268),
    "gato": _r(281, 285),
    "ave": _r(7, 24) + _r(80, 100) + _r(127, 146),
    "animal": _r(269, 280) + _r(286, 297) + _r(339, 354) + _r(355, 368) + [101, 385, 386],
    "coche": [407, 436, 468, 511, 609, 627, 656, 661, 717, 734, 751, 817, 864],
    "moto": [665, 670],
    "bicicleta": [444, 671, 870, 880],
    "camion": [555, 569, 654, 675, 779, 864, 867],
    "avion": [404, 405, 895, 908],
}
