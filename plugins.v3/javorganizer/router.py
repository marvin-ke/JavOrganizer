"""Target directory selection, actor-based grouping, file naming templates, and feature-based routing."""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .models import JavMetadata, ParsedFile, RoutingRule
from .translator import actor_to_simplified_zh

DEFAULT_TARGET_ROOT = "/媒体库/小姐姐/岛国AV/有码"
DEFAULT_LOCAL_TARGET_ROOT = "/media/JAV整理完成"
DEFAULT_FILE_NAME_TEMPLATE = "{number} - {actor}"
DEFAULT_ROUTING_RULES = (
    "domestic => /媒体库/小姐姐/国产传媒/{brand}\n"
    "leak => /媒体库/小姐姐/岛国AV/无码流出\n"
    "cracked => /媒体库/小姐姐/岛国AV/无码破解\n"
    "uncensored => /媒体库/小姐姐/岛国AV/无码\n"
    "chinese => /媒体库/小姐姐/岛国AV/有码中字"
)


def parse_routing_rules(raw_rules: str) -> List[RoutingRule]:
    rules: List[RoutingRule] = []
    if not raw_rules:
        return rules
    for line in str(raw_rules).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=>" in line:
            cond, target = line.split("=>", 1)
        elif "=" in line:
            cond, target = line.split("=", 1)
        else:
            continue
        cond = cond.strip().lower()
        target = "/" + target.strip().strip("/")
        if cond and target != "/":
            rules.append(RoutingRule(condition=cond, target_dir=target))
    return rules


def _match_condition(cond: str, parsed: ParsedFile, meta: Optional[JavMetadata] = None) -> bool:
    """Match pipe/comma-separated feature conditions."""
    tokens = [t.strip().lower() for t in cond.replace(",", "|").split("|") if t.strip()]
    studio_text = ((meta.studio if meta else "") + " " + (meta.maker if meta else "")).lower()
    tags_text = " ".join(meta.tags + meta.genres).lower() if meta else ""

    for t in tokens:
        if t in ("domestic", "国产", "國產", "麻豆") and parsed.category == "domestic":
            return True
        if t in ("leak", "流出") and parsed.is_leak:
            return True
        if t in ("uncensored", "无码", "無碼") and parsed.is_uncensored:
            return True
        if t in ("ltx",) and getattr(parsed, "is_ltx", False):
            return True
        if t in ("cracked", "破解") and parsed.is_cracked:
            return True
        if t in ("chinese", "sub", "中字") and parsed.has_chinese_sub:
            return True
        if t in ("fc2",) and parsed.category == "fc2":
            return True
        if t in ("amateur", "素人") and parsed.category == "amateur":
            return True
        if t in ("4k", "8k") and (parsed.is_4k or parsed.is_8k):
            return True
        if t.startswith("studio:") and t[7:] in studio_text:
            return True
        if t.startswith("tag:") and t[4:] in tags_text:
            return True
    return False


def _sanitize_segment(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "-", (text or "").strip()).strip(". ")


def resolve_actor_folder(meta: Optional[JavMetadata], multi_actor_mode: str = "first") -> str:
    """提取主演名称并清理非法路径字符，支持按首位主演或多人共演归类."""
    if not meta or not meta.actors:
        return "未知女优"
    names = []
    for a in meta.actors:
        n = _sanitize_segment(actor_to_simplified_zh(a.name or ""))
        if n and n not in names:
            names.append(n)
    if not names:
        return "未知女优"
    if multi_actor_mode == "collab" and len(names) > 1:
        return "多人共演"
    return names[0]


def resolve_actor_display(meta: Optional[JavMetadata], multi_actor_mode: str = "first") -> str:
    """提取用于文件名的演员名称（若未抓到演员则回退为空字符串，避免出现 - 未知女优）."""
    if not meta or not meta.actors:
        return ""
    names = []
    for a in meta.actors:
        n = _sanitize_segment(actor_to_simplified_zh(a.name or ""))
        if n and n not in names:
            names.append(n)
    if not names:
        return ""
    if multi_actor_mode == "collab" and len(names) > 1:
        return "多人共演"
    return names[0]


def build_file_stem(
    parsed: ParsedFile,
    meta: Optional[JavMetadata] = None,
    preserve_suffix: bool = True,
    file_name_template: str = DEFAULT_FILE_NAME_TEMPLATE,
    multi_actor_mode: str = "first",
) -> str:
    """
    生成最终文件名前缀（stem），同时用于视频本体及同级 .nfo / -poster.jpg / -fanart.jpg / .chs.srt。
    支持模板变量：{number}、{actor}、{title}、{suffix}。
    默认模板 "{number} - {actor}" 生成如：SNOS-093 - 瀬戸環奈
    """
    base_num = parsed.output_stem if preserve_suffix else f"{parsed.number}{parsed.part_suffix}"
    suffix_str = parsed.canonical_suffix if preserve_suffix else parsed.part_suffix
    actor_str = resolve_actor_display(meta, multi_actor_mode=multi_actor_mode)
    title_str = _sanitize_segment(meta.display_title) if meta and meta.display_title else ""
    if title_str.upper().startswith(parsed.number.upper()):
        title_str = title_str[len(parsed.number):].lstrip(" -_")

    tpl = (file_name_template or "").strip()
    if not tpl:
        return base_num

    # 若模板包含 {actor} 但当前影片无演员信息，自动去掉 " - {actor}" 分隔符保持整洁
    if "{actor}" in tpl and not actor_str:
        tpl = re.sub(r"\s*[-_·]\s*\{actor\}", "", tpl)
        tpl = re.sub(r"\{actor\}\s*[-_·]\s*", "", tpl)
        tpl = tpl.replace("{actor}", "")

    if "{title}" in tpl and not title_str:
        tpl = re.sub(r"\s*[-_·]\s*\{title\}", "", tpl)
        tpl = re.sub(r"\{title\}\s*[-_·]\s*", "", tpl)
        tpl = tpl.replace("{title}", "")

    stem = (
        tpl.replace("{number}", base_num)
        .replace("{raw_number}", parsed.number)
        .replace("{actor}", actor_str)
        .replace("{title}", title_str)
        .replace("{suffix}", suffix_str)
    )
    stem = _sanitize_segment(re.sub(r"\s{2,}", " ", stem))
    if len(stem) > 140:
        stem = stem[:140].rstrip(" -_.")
    return stem or base_num


def resolve_target_dir(
    parsed: ParsedFile,
    default_root: str = DEFAULT_TARGET_ROOT,
    raw_rules: str = DEFAULT_ROUTING_RULES,
    meta: Optional[JavMetadata] = None,
    group_by_actor: bool = False,
    multi_actor_mode: str = "first",
    use_routing_rules: bool = True,
) -> str:
    """解析目标基础目录，支持按女优姓名建主文件夹."""
    base = "/" + (default_root or DEFAULT_TARGET_ROOT).strip().strip("/")
    brand_name = ""
    if meta and meta.studio and parsed.category == "domestic":
        brand_name = meta.studio.strip()
    if not brand_name:
        brand_name = parsed.brand or "其他国产"
    brand_name = brand_name.replace("/", "-").strip() or "其他国产"

    actor_name = resolve_actor_folder(meta, multi_actor_mode=multi_actor_mode)

    matched_dir = base
    if use_routing_rules:
        for rule in parse_routing_rules(raw_rules):
            if _match_condition(rule.condition, parsed, meta):
                matched_dir = (
                    rule.target_dir.replace("{brand}", brand_name)
                    .replace("{studio}", brand_name)
                    .replace("{actor}", actor_name)
                )
                break
        else:
            matched_dir = matched_dir.replace("{brand}", brand_name).replace("{studio}", brand_name).replace("{actor}", actor_name)
    else:
        matched_dir = matched_dir.replace("{brand}", brand_name).replace("{studio}", brand_name).replace("{actor}", actor_name)

    if group_by_actor and "{actor}" not in matched_dir and "{actor}" not in (default_root or ""):
        matched_dir = f"{matched_dir.rstrip('/')}/{actor_name}"

    return matched_dir


def build_target_paths(
    parsed: ParsedFile,
    default_root: str = DEFAULT_TARGET_ROOT,
    raw_rules: str = DEFAULT_ROUTING_RULES,
    preserve_suffix: bool = True,
    meta: Optional[JavMetadata] = None,
    library_root: Optional[str] = None,
    group_by_actor: bool = False,
    multi_actor_mode: str = "first",
    use_routing_rules: bool = True,
    file_name_template: str = DEFAULT_FILE_NAME_TEMPLATE,
) -> Tuple[str, str, str]:
    """
    Returns (target_folder_abs, target_file_abs, rename_str_for_mp).
    """
    base_dir = resolve_target_dir(
        parsed,
        default_root,
        raw_rules,
        meta,
        group_by_actor=group_by_actor,
        multi_actor_mode=multi_actor_mode,
        use_routing_rules=use_routing_rules,
    )
    stem = build_file_stem(
        parsed=parsed,
        meta=meta,
        preserve_suffix=preserve_suffix,
        file_name_template=file_name_template,
        multi_actor_mode=multi_actor_mode,
    )
    folder_abs = f"{base_dir}/{parsed.number}"
    file_abs = f"{folder_abs}/{stem}{parsed.ext}"

    rename_str = file_abs
    if library_root:
        root_norm = "/" + str(library_root).strip().strip("/")
        if file_abs.startswith(root_norm + "/"):
            rename_str = file_abs[len(root_norm) + 1 :]
    return folder_abs, file_abs, rename_str
