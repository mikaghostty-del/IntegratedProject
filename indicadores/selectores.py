from .models import MetaItem


def metas_del_grupo(actor, cargo, periodo):
    return MetaItem.objects.filter(item__delegacion_id=actor.delegacion_id,
        item__cargo=cargo, periodo=periodo).select_related('item').order_by('pk')
