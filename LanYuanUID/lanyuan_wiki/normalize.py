"""把 wikitext 模板参数收敛成图鉴条目（角色 / 奇波 / 灵子 / 物品 / 装备 / 套装）。"""

import re

from .lookup import lookup_element, lookup_elements, lookup_group, lookup_kibo_tag, lookup_profession
from .models import (
    AccessoryAtlas,
    AccessoryAttr,
    AccessoryDict,
    EvolutionPet,
    HeroDict,
    ItemDict,
    PetDict,
    SkillDict,
    SmwRow,
    SpiritAttr,
    SpiritDict,
    SuitDict,
    SuitFull,
    SuitTier,
    TalentItemDict,
    TraitDict,
    VoiceDict,
)
from .parser import (
    build_skill_desc_html,
    parse_rarity_stars,
    parse_rich_text,
    rarity_class,
    split_levels,
    split_list,
    strip_html,
)

KIBO_SKILL_LEVEL_COUNT = 5
SPIRIT_ATTR_ORDER = ["基础攻击", "基础物理防御", "基础魔法防御", "", "基础生命"]
TYPE_MAP = {"武器": 1, "上装": 2, "下装": 3, "耳环": 4, "戒指": 5}
TIER_SUFFIXES = [
    "狂力",
    "披甲",
    "束甲",
    "降声",
    "之环",
    "刺剑",
    "战甲",
    "短甲",
    "耳环",
    "戒指",
    "法杖",
    "斗篷",
    "护腿",
    "耳饰",
    "指环",
    "刺弓",
    "披风",
    "重剑",
    "重甲",
    "护甲",
    "耳坠",
    "弓",
    "之束",
    "幽行",
    "飞翼",
    "辉环",
]


def param(params: dict[str, str], key: str) -> str:
    return params[key] if key in params else ""


def meta_of(row: SmwRow, key: str) -> str:
    return row["meta"][key] if key in row["meta"] else ""


def _pick(params: dict[str, str], key: str, row: SmwRow) -> str:
    direct = param(params, key)
    return direct if direct else meta_of(row, key)


def _parse_skills(params: dict[str, str]) -> list[SkillDict]:
    skills: list[SkillDict] = []
    for i in range(1, 7):
        name = param(params, f"技能{i}名")
        if not name or name == "0":
            continue
        attr_levels = split_levels(param(params, f"技能{i}属性值"))
        max_level = attr_levels[-1] if attr_levels else []
        template = param(params, f"技能{i}模板")
        raw_desc = param(params, f"技能{i}描述")
        skills.append(
            {
                "name": name,
                "icon": param(params, f"技能{i}图"),
                "desc": strip_html(raw_desc),
                "descHtml": build_skill_desc_html(template, max_level) if template else parse_rich_text(raw_desc),
                "template": template,
                "special": param(params, f"技能{i}星脉密语"),
                "attrNames": split_list(param(params, f"技能{i}属性名")),
                "attrLevels": attr_levels,
                "maxLevel": max_level,
                "level": len(attr_levels) if attr_levels else 1,
            }
        )
    return skills


def _parse_talents(params: dict[str, str]) -> list[TalentItemDict]:
    """星赐：wiki 模板给的是「星赐N名=名称1、名称2…」与「星赐N升阶=攻击+8…」。"""
    talents: list[TalentItemDict] = []
    for level in range(1, 13):
        names = param(params, f"星赐{level}名").strip()
        if not names:
            continue
        talents.append(
            {
                "level": level,
                "names": names,
                "upgrade": param(params, f"星赐{level}升阶").strip(),
            }
        )
    return talents


def _parse_voices(params: dict[str, str], prefix: str, count_key: str) -> list[VoiceDict]:
    raw_count = param(params, count_key)
    count = int(raw_count) if raw_count.isdigit() else 0
    voices: list[VoiceDict] = []
    for i in range(1, count + 1):
        name = param(params, f"{prefix}{i}名")
        body = strip_html(param(params, f"{prefix}{i}文本"))
        if name or body:
            voices.append({"name": name, "text": body})
    return voices


def normalize_hero(params: dict[str, str], row: SmwRow) -> HeroDict:
    hero_id = param(params, "id") or row["id"]
    # BWIKI 偶尔在中文名里夹空格（如「源 千代」），去掉以免按名称查不到
    name = re.sub(r"\s+", "", _pick(params, "名称", row))
    element_text = _pick(params, "元素", row)
    stars = parse_rarity_stars(_pick(params, "稀有度", row))
    profession = _pick(params, "职业", row)
    group = _pick(params, "阵营", row)
    return {
        "id": hero_id,
        "page": row["page"],
        "name": name,
        "englishName": param(params, "英文名"),
        "rarity": _pick(params, "稀有度", row),
        "rarityStars": stars,
        "rarityClass": rarity_class(stars),
        "profession": profession,
        "professionData": lookup_profession(profession),
        "element": element_text,
        "elementData": lookup_element(element_text),
        "elements": lookup_elements(element_text),
        "group": group,
        "groupData": lookup_group(group),
        "race": _pick(params, "种族", row),
        "birthday": param(params, "生日"),
        "weapon": param(params, "武器"),
        "desc": strip_html(param(params, "描述")),
        "intro": strip_html(_pick(params, "介绍", row)),
        "headIcon": f"tex_hero_head_{hero_id}.png",
        "avatarIcon": f"tex_icon_hero_m_{hero_id}.png",
        "listIcon": f"tex_hero_head_{hero_id}.png",
        "portraitIcon": f"tex_icon_hero_get_{hero_id}.png",
        "skills": _parse_skills(params),
        "talents": _parse_talents(params),
        "voices": _parse_voices(params, "角色语音", "角色语音数"),
        "battleVoices": _parse_voices(params, "战斗语音", "战斗语音数"),
        "exploreVoices": _parse_voices(params, "探索语音", "探索语音数"),
    }


def _parse_kibo_skill(params: dict[str, str], prefix: str) -> SkillDict | None:
    name = param(params, prefix)
    if not name:
        return None
    levels: list[str] = []
    for i in range(1, KIBO_SKILL_LEVEL_COUNT + 1):
        raw = param(params, f"{prefix}描述{i}")
        if raw:
            levels.append(parse_rich_text(raw))
    desc_html = levels[-1] if levels else ""
    max_raw = param(params, f"{prefix}描述{len(levels)}") if levels else ""
    return {
        "name": name,
        "icon": param(params, f"{prefix}图"),
        "desc": strip_html(max_raw),
        "descHtml": desc_html,
        "template": "",
        "special": "",
        "attrNames": [],
        "attrLevels": [],
        "maxLevel": [],
        "level": len(levels) if levels else 1,
    }


def _parse_traits(params: dict[str, str]) -> list[TraitDict]:
    traits: list[TraitDict] = []
    for i in range(1, 4):
        name = param(params, f"特性{i}")
        if not name:
            continue
        traits.append({"name": name, "desc": strip_html(param(params, f"特性{i}描述"))})
    return traits


def normalize_kibo(params: dict[str, str], row: SmwRow) -> PetDict:
    kibo_id = param(params, "id") or row["id"]
    element_text = _pick(params, "元素", row)
    tag = _pick(params, "标签", row)
    height = param(params, "身高")
    match = re.search(r"([\d.]+)", height)
    skills: list[SkillDict] = []
    for i in (1, 2):
        skill = _parse_kibo_skill(params, f"技能{i}")
        if skill is not None:
            skills.append(skill)
    return {
        "id": kibo_id,
        "page": row["page"],
        "name": _pick(params, "名称", row),
        "element": element_text,
        "elements": lookup_elements(element_text),
        "race": [part.strip() for part in param(params, "种族").split("·") if part.strip()],
        "stage": _pick(params, "阶段", row),
        "tag": tag,
        "tagData": lookup_kibo_tag(tag),
        "height": height,
        "heightCm": int(float(match.group(1))) if match is not None else 0,
        "sizeType": param(params, "体型"),
        "traits": _parse_traits(params),
        "feature": param(params, "特征"),
        "homeJobs": param(params, "家园工种"),
        "drops": param(params, "掉落素材"),
        "desc": strip_html(param(params, "描述")),
        "petIcon": f"tex_icon_pet_{kibo_id}.png",
        "fixedSkill": _parse_kibo_skill(params, "固定技能"),
        "skills": skills,
        "breakSkill": _parse_kibo_skill(params, "合击技能"),
        "evolutionSeries": param(params, "进化系列"),
        "evolutionNext": _pick(params, "进化下级", row),
        "evolutionNextMaterial": param(params, "进化下级材料"),
        "evolutionNextLevel": param(params, "进化下级等级"),
        "evolution": [],
        "evolutionName": "",
        "kiboBoxCardIcon": None,
        "size": 0,
    }


def is_kibo_story_special(pet: PetDict) -> bool:
    return "特殊" in pet["page"]


def _evolution_next_name(value: str) -> str:
    return value.strip()


def build_kibo_evolution_chains(pets: dict[str, PetDict]) -> None:
    by_page: dict[str, str] = {}
    by_name: dict[str, str] = {}
    for pet_id, pet in pets.items():
        if is_kibo_story_special(pet):
            continue
        by_page[pet["page"]] = pet_id
        if pet["name"]:
            by_name[pet["name"]] = pet_id

    def resolve(next_name: str) -> str | None:
        if not next_name:
            return None
        if next_name in by_page:
            return by_page[next_name]
        return by_name[next_name] if next_name in by_name else None

    prev_by_next: dict[str, list[str]] = {}
    for pet in pets.values():
        if is_kibo_story_special(pet):
            continue
        next_id = resolve(_evolution_next_name(pet["evolutionNext"]))
        if next_id is None or next_id not in pets or is_kibo_story_special(pets[next_id]):
            continue
        prev_by_next.setdefault(next_id, []).append(pet["id"])

    def find_root(pet_id: str) -> str:
        root = pet_id
        visited = {pet_id}
        while True:
            prev_ids = prev_by_next.get(root)
            if not prev_ids:
                break
            candidate = sorted(prev_ids, key=lambda i: int(i) if i.isdigit() else 0)[0]
            if candidate in visited:
                break
            visited.add(candidate)
            root = candidate
        return root

    def forward_chain(root_id: str) -> list[str]:
        chain: list[str] = []
        current: str | None = root_id
        visited: set[str] = set()
        while current is not None and current not in visited:
            visited.add(current)
            pet = pets[current] if current in pets else None
            if pet is None or not pet["name"]:
                break
            chain.append(current)
            next_name = _evolution_next_name(pet["evolutionNext"])
            current = resolve(next_name) if next_name else None
        return chain

    for pet in pets.values():
        if not pet["id"] or is_kibo_story_special(pet):
            continue
        root_id = find_root(pet["id"])
        chain = forward_chain(root_id)
        evolution: list[EvolutionPet] = []
        for cid in chain:
            if cid not in pets:
                continue
            target = pets[cid]
            if not target["name"] or is_kibo_story_special(target):
                continue
            evolution.append(
                {
                    "id": target["id"],
                    "name": target["name"],
                    "petIcon": target["petIcon"],
                    "stage": target["stage"],
                }
            )
        pet["evolution"] = evolution
        root_series = pets[root_id]["evolutionSeries"] if root_id in pets else ""
        pet["evolutionName"] = pet["evolutionSeries"] or root_series or "成长"


def build_spirit_attrs(params: dict[str, str]) -> list[SpiritAttr]:
    attribute = param(params, "属性")
    names: list[str] = []
    for key in SPIRIT_ATTR_ORDER:
        candidate = key or attribute
        if candidate and candidate not in names:
            names.append(candidate)
    attrs: list[SpiritAttr] = []
    for name in names:
        lv1 = param(params, name)
        lv80 = param(params, f"80{name}")
        if lv1 or lv80:
            attrs.append({"name": name, "lv1": lv1, "lv80": lv80})
    return attrs


def normalize_spirit(params: dict[str, str], row: SmwRow) -> SpiritDict:
    spirit_id = param(params, "id") or row["id"]
    stars = parse_rarity_stars(_pick(params, "稀有度", row))
    profession = _pick(params, "职业", row)
    image = _pick(params, "图片", row)
    image2 = param(params, "图片2")
    return {
        "id": spirit_id,
        "page": row["page"],
        "name": _pick(params, "名称", row),
        "rarity": _pick(params, "稀有度", row),
        "rarityStars": stars,
        "rarityClass": rarity_class(stars),
        "profession": profession,
        "professionData": lookup_profession(profession),
        "attribute": _pick(params, "属性", row),
        "image": image,
        "image2": image2,
        "version": param(params, "实装版本"),
        "attrs": build_spirit_attrs(params),
        "desc": strip_html(param(params, "描述")),
        "skillDesc": strip_html(param(params, "技能描述")),
        "maxSkillDesc": strip_html(param(params, "满星技能描述")),
        "relatedHero": param(params, "相关角色"),
        "portraitIcon": image2 or image,
    }


def normalize_item(params: dict[str, str], row: SmwRow) -> ItemDict:
    item_id = param(params, "id") or row["id"]
    stars = parse_rarity_stars(_pick(params, "稀有度", row))
    type_name = param(params, "类型") or param(params, "料理类型") or meta_of(row, "类型")
    return {
        "id": item_id,
        "page": row["page"],
        "name": _pick(params, "名称", row),
        "typeName": type_name,
        "rarity": stars,
        "rarityClass": rarity_class(stars),
        "rarityText": _pick(params, "稀有度", row),
        "image": _pick(params, "图片", row),
        "image2": param(params, "图片2"),
        "version": param(params, "实装版本"),
        "desc": strip_html(param(params, "描述")),
        "source": param(params, "获取方式"),
        "effect": strip_html(param(params, "效果")),
    }


def parse_attr_range(raw: str) -> dict[str, str]:
    parts = [s.strip() for s in str(raw).split(",") if s.strip()]
    if len(parts) >= 2:
        return {"base": parts[0], "max": parts[-1], "text": f"{parts[0]}/{parts[-1]}"}
    if len(parts) == 1:
        return {"base": parts[0], "max": parts[0], "text": parts[0]}
    return {"base": "", "max": "", "text": ""}


def _attr_text(params: dict[str, str], prefix: str, index: int) -> str:
    initial = param(params, f"{prefix}{index}初始")
    best = param(params, f"{prefix}{index}满级")
    if initial and best:
        return f"{initial}/{best}"
    return initial or best


def _parse_main_attrs(params: dict[str, str]) -> list[AccessoryAttr]:
    attrs: list[AccessoryAttr] = []
    for i in (1, 2):
        name = param(params, f"主属性{i}")
        if not name:
            continue
        initial = param(params, f"主属性{i}初始")
        best = param(params, f"主属性{i}满级")
        attrs.append(
            {
                "name": name,
                "value": _attr_text(params, "主属性", i),
                "base": initial,
                "max": best,
                "enhanceLevel": 0,
                "enhanceLabel": "",
            }
        )
    return attrs


def _parse_sub_attrs(params: dict[str, str]) -> list[AccessoryAttr]:
    """装备页的副词条是「词条N名 / 词条N等级 / 词条N数值」三件套，按序号连续取。"""
    attrs: list[AccessoryAttr] = []
    index = 0
    while True:
        name = param(params, f"词条{index}名")
        if not name:
            return attrs
        level = param(params, f"词条{index}等级")
        attrs.append(
            {
                "name": name,
                "value": param(params, f"词条{index}数值"),
                "base": "",
                "max": "",
                "enhanceLevel": int(level) if level.isdigit() else 0,
                "enhanceLabel": f"+{level}" if level else "",
            }
        )
        index += 1


def normalize_accessory(params: dict[str, str], row: SmwRow) -> AccessoryDict:
    accessory_id = param(params, "id") or row["id"]
    stars = parse_rarity_stars(_pick(params, "稀有度", row))
    class_id = rarity_class(stars)
    type_name = _pick(params, "类型", row)
    return {
        "id": accessory_id,
        "page": row["page"],
        "name": _pick(params, "名称", row),
        "typeName": type_name,
        "type": TYPE_MAP.get(type_name, 0),
        "rarity": stars,
        "rarityClass": class_id,
        "rarityText": _pick(params, "稀有度", row),
        "image": _pick(params, "图片", row),
        "desc": strip_html(_pick(params, "描述", row)),
        "source": param(params, "获取方式"),
        "version": param(params, "实装版本"),
        "suitName": _pick(params, "套装", row),
        "mainAttrs": _parse_main_attrs(params),
        "subAttrs": _parse_sub_attrs(params),
        "maxEnhance": int(param(params, "最高强化")) if param(params, "最高强化").isdigit() else class_id * 3,
    }


def derive_tier_label(name: str) -> str:
    for suffix in TIER_SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name[:2] or name


def sort_accessory_pieces(pieces: list[AccessoryDict]) -> list[AccessoryDict]:
    return sorted(
        pieces,
        key=lambda p: (TYPE_MAP.get(p["typeName"], p["type"] or 99), int(p["id"]) if p["id"].isdigit() else 0),
    )


def num_id(value: str) -> int:
    return int(value) if value.isdigit() else 0


def group_suit_tiers(pieces: list[AccessoryDict]) -> list[SuitTier]:
    """套装的「档位」按装备位（武器 / 上装 / 下装 / 耳环 / 戒指）分组，每个部位再按稀有度排。"""
    groups: dict[str, list[AccessoryDict]] = {}
    for piece in pieces:
        groups.setdefault(piece["typeName"], []).append(piece)
    tiers: list[SuitTier] = []
    for type_name in sorted(groups.keys(), key=lambda name: TYPE_MAP.get(name, 99)):
        sorted_pieces = sorted(groups[type_name], key=lambda p: (-p["rarity"], num_id(p["id"])))
        lead = sorted_pieces[0]
        tiers.append(
            {
                "label": type_name,
                "rarity": lead["rarity"],
                "rarityClass": lead["rarityClass"],
                "rarityText": lead["rarityText"],
                "pieces": sorted_pieces,
                "pieceCount": len(sorted_pieces),
                "coverImage": lead["image"],
            }
        )
    return tiers


def enrich_suit_sets(suits: list[SuitDict], accessories: list[AccessoryDict]) -> list[SuitFull]:
    by_suit: dict[str, list[AccessoryDict]] = {}
    for accessory in accessories:
        if not accessory["suitName"]:
            continue
        by_suit.setdefault(accessory["suitName"], []).append(accessory)

    enriched: list[SuitFull] = []
    for suit in suits:
        pieces = sort_accessory_pieces(by_suit.get(suit["name"], []))
        cover = pieces[0]["image"] if pieces else ""
        for piece in pieces:
            if piece["typeName"] == "武器":
                cover = piece["image"]
                break
        tiers = group_suit_tiers(pieces)
        enriched.append(
            {
                "id": suit["id"],
                "name": suit["name"],
                "effect2": suit["effect2"],
                "effect4": suit["effect4"],
                "skillDesc": suit["skillDesc"],
                "relatedPet": suit["relatedPet"],
                "pieces": pieces,
                "tiers": tiers,
                "tierCount": len(tiers),
                "pieceCount": len(pieces),
                "coverImage": cover,
            }
        )
    return enriched


def build_accessory_atlas_context(
    accessory: AccessoryDict,
    suits: list[SuitFull],
    accessories: list[AccessoryDict],
) -> AccessoryAtlas:
    suit = next((s for s in suits if s["name"] == accessory["suitName"]), None)
    same_suit = [a for a in accessories if a["suitName"] == accessory["suitName"]]
    tiers = suit["tiers"] if suit is not None else group_suit_tiers(sort_accessory_pieces(same_suit))
    current_label = ""
    for tier in tiers:
        if any(piece["id"] == accessory["id"] for piece in tier["pieces"]):
            current_label = tier["label"]
            break
    return {
        "id": accessory["id"],
        "page": accessory["page"],
        "name": accessory["name"],
        "typeName": accessory["typeName"],
        "type": accessory["type"],
        "rarity": accessory["rarity"],
        "rarityClass": accessory["rarityClass"],
        "rarityText": accessory["rarityText"],
        "image": accessory["image"],
        "desc": accessory["desc"],
        "source": accessory["source"],
        "version": accessory["version"],
        "suitName": accessory["suitName"],
        "mainAttrs": accessory["mainAttrs"],
        "subAttrs": accessory["subAttrs"],
        "suitData": suit,
        "suitTiers": tiers,
        "currentTierLabel": current_label,
        "relatedPet": suit["relatedPet"] if suit is not None else "",
        "relatedPetName": suit["relatedPet"] if suit is not None else "",
        "relatedPetIcon": "",
        "effect2": suit["effect2"] if suit is not None else "",
        "effect4": suit["effect4"] if suit is not None else "",
        "maxEnhance": accessory["maxEnhance"],
    }
