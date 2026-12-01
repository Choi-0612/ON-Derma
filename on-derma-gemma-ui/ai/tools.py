import re


TOOL_TERMS = {'퍼프': ('퍼프', '스펀지', '스폰지'), '브러시': ('브러시', '브러쉬', '붓')}
TOOL_FILTER_VERSION = 2


def mentions_tool(text, tool):
    if tool == '손':
        return bool(re.search(r'손(?=$|[\s,.]|으로|을|에|가락|끝|바닥|등)', text))
    return any(bool(re.search(r'붓(?=$|[\s,.]|으로|을|에|끝)', text)) if term == '붓' else term in text for term in TOOL_TERMS[tool])
