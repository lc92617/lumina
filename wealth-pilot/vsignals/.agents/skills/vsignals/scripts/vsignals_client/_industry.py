# -*- coding: utf-8 -*-
from __future__ import annotations

"""申万行业查询 Mixin —— 一/二/三级行业列表、行业树、子行业查询、行业指数行情、个股行业归属。"""

from typing import Any, Optional
from datetime import datetime, timedelta, timezone

class IndustryMixin:
    """申万行业查询 Mixin —— 一/二/三级行业列表、行业树、子行业查询、行业指数行情、个股行业归属。"""

    def get_stock_marketdata(self, secu_code: str) -> dict[str, Any]:
        return self.get("/inner_api/v1.0/stock/marketdata", {"secuCode": secu_code})


    def get_index_by_scope(self) -> dict[str, Any]:
        return self.get("/inner_api/v1.0/common/indexByScope")


    def get_sw_industry_level1_list(self) -> list[dict[str, str]]:
        payload = self.get_index_by_scope()
        data = payload.get("data") if isinstance(payload, dict) else None
        items = data.get("swIndustry") if isinstance(data, dict) else None
        results: list[dict[str, str]] = []
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                code = str(item.get("code") or "").strip()
                name = str(item.get("name") or "").strip()
                if code or name:
                    results.append({"code": code, "name": name})
        return results


    def get_sw_industry_children(self, parent_code: str) -> list[dict[str, Any]]:
        """查询某个申万行业下的子行业（二级/三级），对应 /inner_api/v1.0/common/industry/sw?code=..."""
        payload = self.get("/inner_api/v1.0/common/industry/sw", {"code": parent_code})
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            return []
        results: list[dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            code = str(item.get("code") or "").strip()
            name = str(item.get("name") or "").strip()
            if not code or not name:
                continue
            results.append({
                "code": code,
                "name": name,
                "parent_code": str(item.get("parentCode") or "").strip(),
                "level": item.get("level"),
                "is_leaf": bool(item.get("isLeaf")),
                "order_code": str(item.get("orderCode") or "").strip(),
            })
        return results


    def get_sw_industry_tree(self) -> list[dict[str, Any]]:
        """递归构建完整申万行业树（一级→二级→三级）"""
        level1_list = self.get_sw_industry_level1_list()
        tree: list[dict[str, Any]] = []

        def fetch_children(parent_code: str) -> list[dict[str, Any]]:
            children = self.get_sw_industry_children(parent_code)
            for child in children:
                if not child["is_leaf"]:
                    child["children"] = fetch_children(child["code"])
                else:
                    child["children"] = []
            return children

        for l1 in level1_list:
            node: dict[str, Any] = {
                "code": l1["code"],
                "name": l1["name"],
                "parent_code": "",
                "is_leaf": False,
            }
            node["children"] = fetch_children(node["code"])
            tree.append(node)
        return tree


    def get_sw_industry_flat_list(self) -> list[dict[str, Any]]:
        """获取所有申万行业扁平列表（含一级/二级/三级层级标记）"""
        level1_list = self.get_sw_industry_level1_list()
        flat: list[dict[str, Any]] = []
        for l1 in level1_list:
            flat.append({
                "code": l1["code"],
                "name": l1["name"],
                "level": 1,
                "parent_code": "",
                "level1_code": l1["code"],
                "level1_name": l1["name"],
            })
            children_l2 = self.get_sw_industry_children(l1["code"])
            for l2 in children_l2:
                flat.append({
                    "code": l2["code"],
                    "name": l2["name"],
                    "level": 2,
                    "parent_code": l1["code"],
                    "level1_code": l1["code"],
                    "level1_name": l1["name"],
                })
                if not l2.get("is_leaf"):
                    children_l3 = self.get_sw_industry_children(l2["code"])
                    for l3 in children_l3:
                        flat.append({
                            "code": l3["code"],
                            "name": l3["name"],
                            "level": 3,
                            "parent_code": l2["code"],
                            "level1_code": l1["code"],
                            "level1_name": l1["name"],
                            "level2_code": l2["code"],
                            "level2_name": l2["name"],
                        })
        return flat


    def resolve_industry(self, keyword: str) -> Optional[dict[str, str]]:
        """在全部申万行业（一/二/三级）中按名称或代码模糊匹配一个行业"""
        level1_list = self.get_sw_industry_level1_list()
        kw = keyword.strip().lower()
        # 先在一级行业中按名称匹配
        matched = next((ind for ind in level1_list if kw in str(ind.get("name") or "").lower()), None)
        if matched:
            return matched
        # 再在二、三级行业中按名称或代码匹配
        flat = self.get_sw_industry_flat_list()
        for item in flat:
            if kw in str(item.get("name") or "").lower() or kw == str(item.get("code") or "").lower():
                return {"code": item["code"], "name": item["name"]}
        return None


    def get_security_industry(self, secu_code: str) -> dict[str, Any]:
        payload = self.get_stock_marketdata(secu_code)
        data = payload.get("data") if isinstance(payload, dict) else None
        industry = data.get("industry") if isinstance(data, dict) else None
        levels: list[dict[str, str]] = []
        if isinstance(industry, list):
            for item in industry:
                if not isinstance(item, dict):
                    continue
                code = str(item.get("code") or "").strip()
                name = str(item.get("name") or "").strip()
                if code or name:
                    levels.append({"code": code, "name": name})
        names = [item["name"] for item in levels if item.get("name")]
        return {
            "levels": levels,
            "level1": names[0] if len(names) > 0 else "",
            "level2": names[1] if len(names) > 1 else "",
            "level3": names[2] if len(names) > 2 else "",
        }
