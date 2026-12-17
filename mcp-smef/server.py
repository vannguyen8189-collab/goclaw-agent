#!/usr/bin/env python3
"""
SMEF Website MCP Server (stdio, JSON-RPC 2.0, zero external dependencies).
Connects GoClaw AI Agent directly to https://nguyenvan.name.vn/ Cloud Database
(Google Apps Script / Google Sheets) for CRM customers, orders, leads, and pricing.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

DEFAULT_API_URL = (
    "https://script.google.com/macros/s/"
    "AKfycbyjVXPOW85Xp0ytWXZQVC9cZulE7G_I25gS853vFBaLOtdBx2P1QDwNn4SbaISjkHWqEA/exec"
)
SMEF_API_URL = os.environ.get("SMEF_API_URL", DEFAULT_API_URL)
HTTP_TIMEOUT = int(os.environ.get("SMEF_HTTP_TIMEOUT", "25"))
STATE_FILE = os.environ.get("SMEF_STATE_FILE", "/app/data/smef-mcp/notified_state.json")

PRODUCTS = [
    {
        "id": 1,
        "name": "Gói Kế toán Thuế trọn gói Startup",
        "type": "service",
        "price": 500000,
        "description": "Dịch vụ kê khai thuế & hoàn thiện sổ sách định kỳ cho doanh nghiệp mới / chưa phát sinh doanh thu",
        "stock": None,
    },
    {
        "id": 2,
        "name": "Khóa học Video Kế toán Thuế cho Founder",
        "type": "digital",
        "price": 1990000,
        "description": "Bộ video thực chiến + biểu mẫu kế toán thuế độc quyền",
        "stock": None,
    },
    {
        "id": 3,
        "name": "Sách Cẩm nang Phòng ngừa Rủi ro Thuế (Bản in)",
        "type": "physical",
        "price": 250000,
        "description": "Sách bìa cứng xuất bản chính hãng, hướng dẫn chi tiết từ A-Z",
        "stock": 50,
    },
    {
        "id": 4,
        "name": "Dịch vụ Tư vấn & Test nhận tiền Sepay",
        "type": "service",
        "price": 2000,
        "description": "Gói test chuyển tiền tự động 2.000đ kết nối ngân hàng Sepay",
        "stock": None,
    },
]

SERVICE_TIERS = [
    {
        "tier": "Công ty mới / chưa phát sinh doanh thu",
        "price_monthly_vnd": 500000,
        "price_quarterly_vnd": 1500000,
        "includes": "Nộp tờ khai môn bài, GTGT quý, lập BCTC năm, chuẩn hóa sổ sách từ đầu",
    },
    {
        "tier": "Thương mại, dịch vụ (< 20 hóa đơn/tháng)",
        "price_monthly_vnd": 1000000,
        "price_quarterly_vnd": 3000000,
        "includes": "Kê khai định kỳ, hạch toán chi tiết, kiểm tra hóa đơn rủi ro hàng tuần, lập BCTC & quyết toán",
    },
    {
        "tier": "Sản xuất, xây dựng (tính giá thành)",
        "price_monthly_vnd": 1500000,
        "price_quarterly_vnd": 4500000,
        "includes": "Kế toán trọn gói + tính giá thành sản phẩm/công trình + đại diện giải trình thanh tra thuế",
    },
]


def http_get_json(url: str) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "smef-mcp/1.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def http_post_json(url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "text/plain;charset=utf-8",
            "Accept": "application/json",
            "User-Agent": "smef-mcp/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def tool_list_orders(args: Dict[str, Any]) -> Dict[str, Any]:
    status_filter = str(args.get("status", "all") or "all").strip().lower()
    search = str(args.get("search", "") or "").strip().lower()
    limit = int(args.get("limit", 20) or 20)
    limit = max(1, min(limit, 100))

    db = http_get_json(SMEF_API_URL)
    if not db.get("success"):
        raise RuntimeError(f"Website API returned failure: {db}")

    orders: List[Dict[str, Any]] = db.get("orders") or []
    filtered = []
    for o in orders:
        o_status = str(o.get("status", "")).lower()
        if status_filter != "all" and o_status != status_filter:
            continue
        if search:
            haystack = " ".join(
                str(o.get(k, "") or "")
                for k in ("customer_name", "customer_phone", "customer_email", "payment_code", "product_name", "id")
            ).lower()
            if search not in haystack:
                continue
        filtered.append(o)

    success_orders = [o for o in orders if str(o.get("status", "")).lower() == "success"]
    pending_orders = [o for o in orders if str(o.get("status", "")).lower() == "pending"]
    total_revenue = sum(float(o.get("amount") or 0) for o in success_orders)

    return {
        "summary": {
            "total_orders": len(orders),
            "pending_count": len(pending_orders),
            "success_count": len(success_orders),
            "total_success_revenue_vnd": total_revenue,
            "matched_count": len(filtered),
        },
        "orders": filtered[:limit],
    }


def tool_list_customers(args: Dict[str, Any]) -> Dict[str, Any]:
    search = str(args.get("search", "") or "").strip().lower()
    limit = int(args.get("limit", 20) or 20)
    limit = max(1, min(limit, 100))

    db = http_get_json(SMEF_API_URL)
    if not db.get("success"):
        raise RuntimeError(f"Website API returned failure: {db}")

    customers: List[Dict[str, Any]] = db.get("customers") or []
    filtered = []
    for c in customers:
        if search:
            haystack = " ".join(
                str(c.get(k, "") or "")
                for k in ("name", "phone", "email", "service", "notes", "status", "id")
            ).lower()
            if search not in haystack:
                continue
        filtered.append(c)

    return {
        "total_customers": len(customers),
        "matched_count": len(filtered),
        "customers": filtered[:limit],
    }


def tool_create_lead(args: Dict[str, Any]) -> Dict[str, Any]:
    name = str(args.get("name", "") or "").strip()
    phone = str(args.get("phone", "") or "").strip()
    email = str(args.get("email", "") or "").strip()
    company = str(args.get("company", "") or "").strip()
    service = str(args.get("service", "Gói Tiêu Chuẩn") or "Gói Tiêu Chuẩn").strip()
    notes = str(args.get("notes", "") or "").strip()

    if not name or not phone:
        raise ValueError("Missing required fields: 'name' and 'phone' are required.")

    full_notes = f"{company} - {notes}".strip(" -") if company else notes
    payload = {
        "action": "create_lead",
        "name": name,
        "phone": phone,
        "email": email,
        "company": company,
        "notes": full_notes,
        "service": service,
    }
    res = http_post_json(SMEF_API_URL, payload)
    return {"api_response": res, "submitted_lead": payload}


def tool_create_order(args: Dict[str, Any]) -> Dict[str, Any]:
    customer_name = str(args.get("customer_name", "") or "").strip()
    customer_phone = str(args.get("customer_phone", "") or "").strip()
    customer_email = str(args.get("customer_email", "") or "").strip()
    product_id = int(args.get("product_id", 1) or 1)
    status = str(args.get("status", "pending") or "pending").strip().lower()
    if status not in ("pending", "success"):
        status = "pending"

    if not customer_name or not customer_phone:
        raise ValueError("Missing required fields: 'customer_name' and 'customer_phone' are required.")

    matched_prod = next((p for p in PRODUCTS if p["id"] == product_id), None)
    product_name = str(args.get("product_name", "") or "").strip()
    if not product_name:
        product_name = matched_prod["name"] if matched_prod else f"Sản phẩm #{product_id}"

    amount = args.get("amount")
    if amount is None or amount == "":
        amount = matched_prod["price"] if matched_prod else 0
    amount = float(amount)

    payload = {
        "action": "create_order",
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "customer_email": customer_email,
        "product_id": product_id,
        "product_name": product_name,
        "amount": amount,
        "status": status,
    }
    res = http_post_json(SMEF_API_URL, payload)
    return {"api_response": res, "submitted_order": payload}


def tool_delete_order(args: Dict[str, Any]) -> Dict[str, Any]:
    order_id = args.get("id")
    confirm = bool(args.get("confirm", False))
    if order_id is None:
        raise ValueError("Missing required field 'id' (order ID to delete).")
    if not confirm:
        raise ValueError("Deletion cancelled: pass confirm=true to confirm deleting the order.")

    payload = {"action": "delete_order", "id": int(order_id)}
    res = http_post_json(SMEF_API_URL, payload)
    return {"api_response": res, "deleted_order_id": int(order_id)}


def tool_list_products_and_pricing(_args: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "website": "https://nguyenvan.name.vn/",
        "hotline_zalo": "Ms Vân - 0974.398.950",
        "promotions": [
            "Giảm 50% phí dịch vụ tháng đầu tiên cho khách hàng mới",
            "Miễn phí 100% gói rà soát rủi ro sổ sách cũ",
            "Cam kết bồi hoàn 100% tiền phạt nếu sai sót do lỗi nghiệp vụ SMEF",
        ],
        "crm_products": PRODUCTS,
        "accounting_service_tiers": SERVICE_TIERS,
    }


def _load_state() -> Optional[Dict[str, List[str]]]:
    if not os.path.exists(STATE_FILE):
        return None
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {
        "notified_order_ids": [str(x) for x in data.get("notified_order_ids", [])],
        "notified_customer_ids": [str(x) for x in data.get("notified_customer_ids", [])],
    }


def _save_state(state: Dict[str, List[str]]) -> None:
    parent = os.path.dirname(STATE_FILE)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{STATE_FILE}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, STATE_FILE)


def tool_check_new_signals(args: Dict[str, Any]) -> Dict[str, Any]:
    mark_notified = bool(args.get("mark_notified", True))

    db = http_get_json(SMEF_API_URL)
    if not db.get("success"):
        raise RuntimeError(f"Website API returned failure: {db}")

    orders: List[Dict[str, Any]] = db.get("orders") or []
    customers: List[Dict[str, Any]] = db.get("customers") or []

    state = _load_state()
    if state is None:
        # Seed baseline with existing records so old historical rows are never re-notified.
        baseline = {
            "notified_order_ids": [str(o.get("id")) for o in orders if o.get("id") is not None],
            "notified_customer_ids": [str(c.get("id")) for c in customers if c.get("id") is not None],
        }
        _save_state(baseline)
        return {
            "has_new": False,
            "initialized_baseline": True,
            "new_orders": [],
            "new_customers": [],
            "summary": {
                "total_orders": len(orders),
                "total_customers": len(customers),
            },
        }

    seen_orders = set(state["notified_order_ids"])
    seen_customers = set(state["notified_customer_ids"])

    new_orders = [o for o in orders if o.get("id") is not None and str(o.get("id")) not in seen_orders]
    new_customers = [c for c in customers if c.get("id") is not None and str(c.get("id")) not in seen_customers]

    if mark_notified and (new_orders or new_customers):
        for o in new_orders:
            seen_orders.add(str(o.get("id")))
        for c in new_customers:
            seen_customers.add(str(c.get("id")))
        _save_state({
            "notified_order_ids": sorted(seen_orders),
            "notified_customer_ids": sorted(seen_customers),
        })

    return {
        "has_new": bool(new_orders or new_customers),
        "new_orders": new_orders,
        "new_customers": new_customers,
        "summary": {
            "total_orders": len(orders),
            "total_customers": len(customers),
            "new_order_count": len(new_orders),
            "new_customer_count": len(new_customers),
        },
    }


TOOLS = [
    {
        "name": "list_orders",
        "description": "Lấy danh sách đơn hàng thực tế từ website SMEF (https://nguyenvan.name.vn/admin), kèm thống kê tổng đơn và doanh thu. Hỗ trợ lọc theo trạng thái và từ khóa tìm kiếm.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["all", "pending", "success"],
                    "description": "Lọc theo trạng thái đơn hàng (mặc định 'all').",
                },
                "search": {
                    "type": "string",
                    "description": "Từ khóa tìm kiếm theo tên khách, SĐT, email, mã thanh toán SMEF..., hoặc tên sản phẩm.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Số lượng đơn hàng tối đa trả về (1-100, mặc định 20).",
                },
            },
        },
    },
    {
        "name": "list_customers",
        "description": "Lấy danh sách khách hàng và leads đã đăng ký từ website SMEF (https://nguyenvan.name.vn/). Hỗ trợ tìm kiếm theo tên, SĐT, email hoặc ghi chú.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "search": {
                    "type": "string",
                    "description": "Từ khóa tìm kiếm khách hàng theo tên, SĐT, email, dịch vụ.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Số lượng khách hàng tối đa trả về (1-100, mặc định 20).",
                },
            },
        },
    },
    {
        "name": "create_lead",
        "description": "Tạo khách hàng tiềm năng (lead) mới lên hệ thống Cloud Database của website SMEF (giống form đăng ký tư vấn trên https://nguyenvan.name.vn/).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Họ và tên khách hàng (bắt buộc)."},
                "phone": {"type": "string", "description": "Số điện thoại hoặc Zalo khách hàng (bắt buộc)."},
                "email": {"type": "string", "description": "Email khách hàng (nếu có sẽ kích hoạt chuỗi email chào mừng)."},
                "company": {"type": "string", "description": "Tên công ty hoặc ngành nghề."},
                "service": {"type": "string", "description": "Dịch vụ quan tâm (mặc định 'Gói Tiêu Chuẩn')."},
                "notes": {"type": "string", "description": "Ghi chú thêm về nhu cầu khách hàng."},
            },
            "required": ["name", "phone"],
        },
    },
    {
        "name": "create_order",
        "description": "Tạo đơn hàng mới lên hệ thống CRM website SMEF (https://nguyenvan.name.vn/admin). Có thể truyền product_id từ 1 đến 4 để tự điền tên sản phẩm và đơn giá.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string", "description": "Tên khách hàng (bắt buộc)."},
                "customer_phone": {"type": "string", "description": "Số điện thoại khách hàng (bắt buộc)."},
                "customer_email": {"type": "string", "description": "Email khách hàng (tùy chọn)."},
                "product_id": {"type": "integer", "description": "ID sản phẩm (1: Gói Startup 500k, 2: Khóa học 1.99tr, 3: Sách 250k, 4: Gói Test 2k)."},
                "product_name": {"type": "string", "description": "Tên sản phẩm/gói (tự điền theo product_id nếu bỏ trống)."},
                "amount": {"type": "number", "description": "Số tiền VNĐ (tự điền theo product_id nếu bỏ trống)."},
                "status": {"type": "string", "enum": ["pending", "success"], "description": "Trạng thái đơn hàng (mặc định 'pending')."},
            },
            "required": ["customer_name", "customer_phone"],
        },
    },
    {
        "name": "delete_order",
        "description": "Xóa một đơn hàng theo ID trên hệ thống CRM website SMEF. Chỉ gọi khi người dùng yêu cầu xóa rõ ràng.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "ID số nguyên của đơn hàng cần xóa (ví dụ 108)."},
                "confirm": {"type": "boolean", "description": "Phải đặt true để xác nhận xóa đơn hàng."},
            },
            "required": ["id", "confirm"],
        },
    },
    {
        "name": "list_products_and_pricing",
        "description": "Tra cứu bảng giá dịch vụ kế toán - thuế SMEF, danh mục sản phẩm (ID 1-4) và các chương trình ưu đãi hiện có trên https://nguyenvan.name.vn/.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "check_new_signals",
        "description": "Kiểm tra xem có đơn hàng mới (orders) hoặc khách hàng/lead mới điền form (customers) trên website SMEF kể từ lần kiểm tra trước không. Tự động đánh dấu đã thông báo để không báo trùng.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mark_notified": {
                    "type": "boolean",
                    "description": "Đặt true (mặc định) để tự động đánh dấu các đơn/khách mới là đã thông báo.",
                },
            },
        },
    },
]

TOOL_HANDLERS = {
    "list_orders": tool_list_orders,
    "list_customers": tool_list_customers,
    "create_lead": tool_create_lead,
    "create_order": tool_create_order,
    "delete_order": tool_delete_order,
    "list_products_and_pricing": tool_list_products_and_pricing,
    "check_new_signals": tool_check_new_signals,
}


def write_response(msg: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    # Notifications (no id) must not receive a response
    if req_id is None:
        return None

    if method == "initialize":
        client_proto = params.get("protocolVersion") or "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": client_proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "smef-mcp", "version": "1.0.0"},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        handler = TOOL_HANDLERS.get(tool_name)
        if not handler:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Unknown tool: {tool_name}"}],
                    "isError": True,
                },
            }
        try:
            result_data = handler(tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result_data, ensure_ascii=False, indent=2),
                        }
                    ],
                    "isError": False,
                },
            }
        except (urllib.error.URLError, ValueError, RuntimeError, Exception) as exc:
            sys.stderr.write(f"[smef-mcp] tool '{tool_name}' error: {exc}\n")
            sys.stderr.flush()
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error executing {tool_name}: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            write_response(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
            )
            continue

        resp = handle_request(req)
        if resp is not None:
            write_response(resp)


if __name__ == "__main__":
    main()
