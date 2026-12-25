"""Red D-FINE (Peng et al., ICLR 2025), copiada de https://github.com/Peterande/D-FINE con licencia Apache 2.0 (ver LICENSE).
Cambios de MR: solo quedan los archivos de la red y su función de pérdida, sin el sistema de configuración ni las librerías de
entrenamiento, y se arma con crear(). El resto del código no se tocó."""


def register(*a, **k):                      # el original anota aquí cada pieza para armarla desde archivos YAML; ya no hace falta
    return lambda c: c


def get_world_size():
    return 1


def is_dist_available_and_initialized():
    return False


from .dfine import DFINE                    # noqa: E402
from .dfine_criterion import DFINECriterion  # noqa: E402
from .dfine_decoder import DFINETransformer  # noqa: E402
from .hgnetv2 import HGNetv2                # noqa: E402
from .hybrid_encoder import HybridEncoder   # noqa: E402
from .matcher import HungarianMatcher       # noqa: E402

TAMANOS = {
    "x": (dict(name="B5"), dict(hidden_dim=384, dim_feedforward=2048), dict(feat_channels=[384] * 3, reg_scale=8)),
    "s": (dict(name="B0", freeze_at=-1, freeze_norm=False, use_lab=True), dict(in_channels=[256, 512, 1024], expansion=0.5, depth_mult=0.34), dict(feat_channels=[256] * 3, num_layers=3)),
}


def crear(letra="x", alto=None, ancho=None, clases=80):
    """clases=81 agrega "persona completa" (clase 80): el cuerpo entero aunque algo lo tape, además de la parte visible (clase 0).
    alto/ancho fijos (múltiplos de 32) para usarlo o convertirlo; None para entrenar con tamaños variados."""
    r, e, d = TAMANOS[letra]
    t = [alto, ancho] if alto else None
    return DFINE(HGNetv2(pretrained=False, **{**dict(return_idx=[1, 2, 3]), **r}), HybridEncoder(eval_spatial_size=t, **e),
                 DFINETransformer(eval_spatial_size=t, num_classes=clases, num_points=[3, 6, 3], **d))


def perdida(clases=80):
    return DFINECriterion(HungarianMatcher(weight_dict=dict(cost_class=2, cost_bbox=5, cost_giou=2), use_focal_loss=True, alpha=0.25, gamma=2.0),
                          dict(loss_vfl=1, loss_bbox=5, loss_giou=2, loss_fgl=0.15, loss_ddf=1.5), ["vfl", "boxes", "local"], alpha=0.75, gamma=2.0, num_classes=clases, reg_max=32)
