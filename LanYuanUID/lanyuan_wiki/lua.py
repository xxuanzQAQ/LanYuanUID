"""最小的 Lua 表字面量解析器，用来读 BWIKI 的「模块:Icon/xxx」只读数据页。"""

import re

"""Lua 值：nil / bool / number / string / 列表 / 表。"""
LuaValue = None | bool | int | float | str | list["LuaValue"] | dict[str, "LuaValue"]


class LuaParseError(Exception):
    pass


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0

    def skip(self) -> None:
        text = self.text
        size = len(text)
        while self.pos < size:
            ch = text[self.pos]
            if ch in " \t\r\n":
                self.pos += 1
                continue
            if ch == "-" and text.startswith("--", self.pos):
                end = text.find("\n", self.pos)
                self.pos = size if end < 0 else end + 1
                continue
            break

    def expect(self, ch: str) -> None:
        self.skip()
        if self.pos >= len(self.text) or self.text[self.pos] != ch:
            raise LuaParseError(f"期望 {ch!r}，位置 {self.pos}")
        self.pos += 1

    def peek(self) -> str:
        self.skip()
        return "" if self.pos >= len(self.text) else self.text[self.pos]

    def table(self) -> LuaValue:
        self.expect("{")
        items: list[LuaValue] = []
        kv: dict[str, LuaValue] = {}
        has_key = False
        while True:
            ch = self.peek()
            if ch == "":
                raise LuaParseError("表未闭合")
            if ch == "}":
                self.pos += 1
                break
            key = self.try_key()
            if key is None:
                items.append(self.value())
            else:
                kv[key] = self.value()
                has_key = True
            separator = self.peek()
            if separator in (",", ";"):
                self.pos += 1
                continue
            if separator == "}":
                self.pos += 1
                break
            raise LuaParseError(f"意外的分隔符 {separator!r}，位置 {self.pos}")
        if has_key:
            for index, item in enumerate(items, start=1):
                kv[str(index)] = item
            return kv
        return items

    def try_key(self) -> str | None:
        save = self.pos
        bracket = self.peek()
        if bracket == "[":
            self.pos += 1
            inner = self.value()
            self.expect("]")
            self.skip()
            if self.pos < len(self.text) and self.text[self.pos] == "=":
                self.pos += 1
                return str(inner)
            self.pos = save
            return None
        ident = self.identifier()
        if ident is None:
            self.pos = save
            return None
        self.skip()
        if self.pos < len(self.text) and self.text[self.pos] == "=":
            self.pos += 1
            return ident
        self.pos = save
        return None

    def identifier(self) -> str | None:
        self.skip()
        start = self.pos
        while self.pos < len(self.text):
            ch = self.text[self.pos]
            if ch.isalnum() or ch == "_":
                self.pos += 1
                continue
            break
        if start == self.pos:
            return None
        return self.text[start : self.pos]

    def value(self) -> LuaValue:
        ch = self.peek()
        if ch == "{":
            return self.table()
        if ch in ('"', "'"):
            return self.string(ch)
        if ch == "[" and self.text.startswith("[[", self.pos):
            return self.long_string()
        if ch == "-" or ch.isdigit():
            return self.number()
        ident = self.identifier()
        if ident is None:
            raise LuaParseError(f"无法解析的值，位置 {self.pos}")
        if ident == "true":
            return True
        if ident == "false":
            return False
        if ident == "nil":
            return None
        raise LuaParseError(f"不支持的字面量 {ident!r}")

    def string(self, quote: str) -> str:
        self.pos += 1
        out: list[str] = []
        while self.pos < len(self.text):
            ch = self.text[self.pos]
            if ch == "\\":
                self.pos += 1
                if self.pos >= len(self.text):
                    break
                esc = self.text[self.pos]
                mapping = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'"}
                out.append(mapping.get(esc, esc))
                self.pos += 1
                continue
            if ch == quote:
                self.pos += 1
                return "".join(out)
            out.append(ch)
            self.pos += 1
        raise LuaParseError("字符串未闭合")

    def long_string(self) -> str:
        self.pos += 2
        end = self.text.find("]]", self.pos)
        if end < 0:
            raise LuaParseError("长字符串未闭合")
        out = self.text[self.pos : end]
        self.pos = end + 2
        return out

    def number(self) -> LuaValue:
        start = self.pos
        while self.pos < len(self.text) and (self.text[self.pos].isdigit() or self.text[self.pos] in ".+-eE"):
            self.pos += 1
        raw = self.text[start : self.pos]
        if "." in raw or "e" in raw.lower():
            return float(raw)
        return int(raw)


def parse_module_list(lua: str, key: str = "data") -> list[dict[str, LuaValue]]:
    """从 Lua 模块源码里取出 `<key> = {...}` 的字典列表；取不到就是空列表。"""
    match = re.search(rf"(?<![A-Za-z0-9_]){re.escape(key)}\s*=", lua)
    if match is None:
        return []
    parser = _Parser(lua)
    parser.pos = match.end()
    value = parser.value()
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]
