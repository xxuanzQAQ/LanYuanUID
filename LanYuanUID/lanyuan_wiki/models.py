"""图鉴数据的结构定义。所有条目都是一层 dict，便于直接塞进 Jinja2 模板与 msgspec 缓存。"""

from typing import TypedDict


class SmwRow(TypedDict):
    page: str
    id: str
    meta: dict[str, str]


class IconRow(TypedDict):
    id: str
    name: str
    icon: list[str]


class ElementData(TypedDict):
    name: str
    id: str
    petElem: str
    skillElem: str
    elementColor: str


class TagData(TypedDict):
    title: str
    battle: str


class SkillDict(TypedDict):
    name: str
    icon: str
    desc: str
    descHtml: str
    template: str
    special: str
    attrNames: list[str]
    attrLevels: list[list[str]]
    maxLevel: list[str]
    level: int


class TalentItemDict(TypedDict):
    level: int
    names: str
    upgrade: str


class VoiceDict(TypedDict):
    name: str
    text: str


class HeroDict(TypedDict):
    id: str
    page: str
    name: str
    englishName: str
    rarity: str
    rarityStars: int
    rarityClass: int
    profession: str
    professionData: IconRow | None
    element: str
    elementData: ElementData
    elements: list[ElementData]
    group: str
    groupData: IconRow | None
    race: str
    birthday: str
    weapon: str
    desc: str
    intro: str
    headIcon: str
    avatarIcon: str
    listIcon: str
    portraitIcon: str
    skills: list[SkillDict]
    talents: list[TalentItemDict]
    voices: list[VoiceDict]
    battleVoices: list[VoiceDict]
    exploreVoices: list[VoiceDict]


class TraitDict(TypedDict):
    name: str
    desc: str


class EvolutionPet(TypedDict):
    id: str
    name: str
    petIcon: str
    stage: str


class PetDict(TypedDict):
    id: str
    page: str
    name: str
    element: str
    elements: list[ElementData]
    race: list[str]
    stage: str
    tag: str
    tagData: TagData
    height: str
    heightCm: int
    sizeType: str
    traits: list[TraitDict]
    feature: str
    homeJobs: str
    drops: str
    desc: str
    petIcon: str
    fixedSkill: SkillDict | None
    skills: list[SkillDict]
    breakSkill: SkillDict | None
    evolutionSeries: str
    evolutionNext: str
    evolutionNextMaterial: str
    evolutionNextLevel: str
    evolution: list[EvolutionPet]
    evolutionName: str
    kiboBoxCardIcon: list[str] | None
    size: int


class SpiritAttr(TypedDict):
    name: str
    lv1: str
    lv80: str


class SpiritDict(TypedDict):
    id: str
    page: str
    name: str
    rarity: str
    rarityStars: int
    rarityClass: int
    profession: str
    professionData: IconRow | None
    attribute: str
    image: str
    image2: str
    version: str
    attrs: list[SpiritAttr]
    desc: str
    skillDesc: str
    maxSkillDesc: str
    relatedHero: str
    portraitIcon: str


class ItemDict(TypedDict):
    id: str
    page: str
    name: str
    typeName: str
    rarity: int
    rarityClass: int
    rarityText: str
    image: str
    image2: str
    version: str
    desc: str
    source: str
    effect: str


class AccessoryAttr(TypedDict):
    name: str
    value: str
    base: str
    max: str
    enhanceLevel: int
    enhanceLabel: str


class AccessoryDict(TypedDict):
    id: str
    page: str
    name: str
    typeName: str
    type: int
    rarity: int
    rarityClass: int
    rarityText: str
    image: str
    desc: str
    source: str
    version: str
    suitName: str
    mainAttrs: list[AccessoryAttr]
    subAttrs: list[AccessoryAttr]
    maxEnhance: int


class SuitDict(TypedDict):
    id: int
    name: str
    effect2: str
    effect4: str
    skillDesc: str
    relatedPet: str


class SuitTier(TypedDict):
    label: str
    rarity: int
    rarityClass: int
    rarityText: str
    pieces: list[AccessoryDict]
    pieceCount: int
    coverImage: str


class SuitFull(SuitDict):
    pieces: list[AccessoryDict]
    tiers: list[SuitTier]
    tierCount: int
    pieceCount: int
    coverImage: str


class AccessoryAtlas(AccessoryDict):
    suitData: SuitFull | None
    suitTiers: list[SuitTier]
    currentTierLabel: str
    relatedPet: str
    relatedPetName: str
    relatedPetIcon: str
    effect2: str
    effect4: str


class LoreSection(TypedDict):
    id: str
    title: str
    level: int
    text: str
    charCount: int


class LorePage(TypedDict):
    slug: str
    title: str
    kind: str
    description: str
    sourceUrl: str
    fetchedAt: str
    sectionCount: int
    sections: list[LoreSection]


class GameData(TypedDict):
    element: list[IconRow]
    groups: list[IconRow]
    profession: list[IconRow]
    heros: dict[str, HeroDict]
    pets: dict[str, PetDict]
    spirits: dict[str, SpiritDict]
    items: dict[str, ItemDict]
    accessories: list[AccessoryDict]
    suits: list[SuitDict]
