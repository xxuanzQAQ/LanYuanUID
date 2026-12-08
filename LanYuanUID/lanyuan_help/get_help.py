from ..lanyuan_render.pages import HELP_GROUPS, help_page, prefix


def get_help_text() -> str:
    lines: list[str] = []
    p = prefix()
    for group_name, items in HELP_GROUPS:
        lines.append(f"【{group_name}】")
        for cmd, desc, _icon in items:
            lines.append(f"{p}{cmd}  {desc}")
        lines.append("")
    return "\n".join(lines).strip()


async def get_help_img() -> bytes:
    return await help_page()


def help_commands() -> list[tuple[str, str]]:
    p = prefix()
    result: list[tuple[str, str]] = []
    for _group_name, items in HELP_GROUPS:
        for cmd, desc, _icon in items:
            result.append((f"{p}{cmd}", desc))
    return result
