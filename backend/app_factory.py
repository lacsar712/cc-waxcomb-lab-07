# -*- coding: utf-8 -*-
from __future__ import annotations
import os
from pathlib import Path
from pyramid.config import Configurator
from pyramid.httpexceptions import HTTPFound
from pyramid.renderers import JSON
from pyramid.response import FileResponse
from auth import ensure_users, login, user_of
from seed import seed_data
from services import hive_gate
from services.policy import policy_bundle
from session_util import current_user, require_login, require_write

FRONTEND = Path(os.environ.get("WAXCOMB_FRONTEND") or str(Path(__file__).resolve().parents[1] / "frontend"))
PAGE_SLUGS = ['hives', 'harvests', 'combs', 'extracts', 'moistures', 'adulterations', 'fills', 'labels']


def create_app():
    ensure_users()
    seed_data()
    with Configurator() as config:
        config.add_route("login", "/login")
        config.add_route("home", "/")
        config.add_route("api_login", "/api/login")
        config.add_route("api_logout", "/api/logout")
        config.add_route("api_me", "/api/me")
        config.add_route("api_policy", "/api/policy")
        config.add_route("api_snapshot", "/api/gate/snapshot")
        config.add_route("api_triage", "/api/gate/triage")
        config.add_route("api_board", "/api/gate/board")
        config.add_route("page_hives", "/hives.html")
        config.add_route("page_harvests", "/harvests.html")
        config.add_route("page_combs", "/combs.html")
        config.add_route("page_extracts", "/extracts.html")
        config.add_route("page_moistures", "/moistures.html")
        config.add_route("page_adulterations", "/adulterations.html")
        config.add_route("page_fills", "/fills.html")
        config.add_route("page_labels", "/labels.html")
        config.add_route("api_list_hives", "/api/hives")
        config.add_route("api_sum_hives", "/api/hives/summary")
        config.add_route("api_create_hives", "/api/hives")
        config.add_route("api_status_hives", "/api/hives/{item_id}/status")
        config.add_route("api_list_harvests", "/api/harvests")
        config.add_route("api_sum_harvests", "/api/harvests/summary")
        config.add_route("api_create_harvests", "/api/harvests")
        config.add_route("api_status_harvests", "/api/harvests/{item_id}/status")
        config.add_route("api_list_combs", "/api/combs")
        config.add_route("api_sum_combs", "/api/combs/summary")
        config.add_route("api_create_combs", "/api/combs")
        config.add_route("api_status_combs", "/api/combs/{item_id}/status")
        config.add_route("api_list_extracts", "/api/extracts")
        config.add_route("api_sum_extracts", "/api/extracts/summary")
        config.add_route("api_create_extracts", "/api/extracts")
        config.add_route("api_status_extracts", "/api/extracts/{item_id}/status")
        config.add_route("api_list_moistures", "/api/moistures")
        config.add_route("api_sum_moistures", "/api/moistures/summary")
        config.add_route("api_create_moistures", "/api/moistures")
        config.add_route("api_status_moistures", "/api/moistures/{item_id}/status")
        config.add_route("api_list_adulterations", "/api/adulterations")
        config.add_route("api_sum_adulterations", "/api/adulterations/summary")
        config.add_route("api_create_adulterations", "/api/adulterations")
        config.add_route("api_status_adulterations", "/api/adulterations/{item_id}/status")
        config.add_route("api_list_fills", "/api/fills")
        config.add_route("api_sum_fills", "/api/fills/summary")
        config.add_route("api_create_fills", "/api/fills")
        config.add_route("api_status_fills", "/api/fills/{item_id}/status")
        config.add_route("api_list_labels", "/api/labels")
        config.add_route("api_sum_labels", "/api/labels/summary")
        config.add_route("api_create_labels", "/api/labels")
        config.add_route("api_status_labels", "/api/labels/{item_id}/status")
        config.add_static_view("static", path=str(FRONTEND), cache_max_age=3600)
        config.add_renderer("json", JSON(ensure_ascii=False))

        def login_page(request):
            return FileResponse(str(FRONTEND / "login.html"), request=request)
        config.add_view(login_page, route_name="login", request_method="GET")

        def home(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            raise HTTPFound(location="/hives.html")
        config.add_view(home, route_name="home", request_method="GET")

        def api_login(request):
            body = request.json_body if isinstance(request.json_body, dict) else {}
            token = login(str(body.get("username") or ""), str(body.get("password") or ""))
            if not token:
                request.response.status = 401
                return {"error": "用户名或密码错误"}
            request.response.set_cookie("waxcomb_session", token, path="/", httponly=True)
            return {"ok": True, "user": user_of(token), "token": token}
        config.add_view(api_login, route_name="api_login", request_method="POST", renderer="json")

        def api_logout(request):
            request.response.delete_cookie("waxcomb_session", path="/")
            return {"ok": True}
        config.add_view(api_logout, route_name="api_logout", request_method="POST", renderer="json")

        def api_me(request):
            return {"user": require_login(request)}
        config.add_view(api_me, route_name="api_me", request_method="GET", renderer="json")

        def api_policy(request):
            require_login(request)
            return policy_bundle()
        config.add_view(api_policy, route_name="api_policy", request_method="GET", renderer="json")

        def api_snapshot(request):
            require_login(request)
            return hive_gate.snapshot(request.params.get("shift_no") or "")
        config.add_view(api_snapshot, route_name="api_snapshot", request_method="GET", renderer="json")

        def api_triage(request):
            require_login(request)
            return hive_gate.triage()
        config.add_view(api_triage, route_name="api_triage", request_method="GET", renderer="json")

        def api_board(request):
            require_login(request)
            return hive_gate.board()
        config.add_view(api_board, route_name="api_board", request_method="GET", renderer="json")

        def _list_hives(request):
            require_login(request)
            from services import hive_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_hives, route_name="api_list_hives", request_method="GET", renderer="json")

        def _sum_hives(request):
            require_login(request)
            from services import hive_svc as svc
            return svc.summarize()
        config.add_view(_sum_hives, route_name="api_sum_hives", request_method="GET", renderer="json")

        def _create_hives(request):
            u = require_write(request)
            from services import hive_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_hives, route_name="api_create_hives", request_method="POST", renderer="json")

        def _status_hives(request):
            u = require_write(request)
            from services import hive_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_hives, route_name="api_status_hives", request_method="POST", renderer="json")

        def _list_harvests(request):
            require_login(request)
            from services import harvest_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_harvests, route_name="api_list_harvests", request_method="GET", renderer="json")

        def _sum_harvests(request):
            require_login(request)
            from services import harvest_svc as svc
            return svc.summarize()
        config.add_view(_sum_harvests, route_name="api_sum_harvests", request_method="GET", renderer="json")

        def _create_harvests(request):
            u = require_write(request)
            from services import harvest_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_harvests, route_name="api_create_harvests", request_method="POST", renderer="json")

        def _status_harvests(request):
            u = require_write(request)
            from services import harvest_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_harvests, route_name="api_status_harvests", request_method="POST", renderer="json")

        def _list_combs(request):
            require_login(request)
            from services import comb_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_combs, route_name="api_list_combs", request_method="GET", renderer="json")

        def _sum_combs(request):
            require_login(request)
            from services import comb_svc as svc
            return svc.summarize()
        config.add_view(_sum_combs, route_name="api_sum_combs", request_method="GET", renderer="json")

        def _create_combs(request):
            u = require_write(request)
            from services import comb_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_combs, route_name="api_create_combs", request_method="POST", renderer="json")

        def _status_combs(request):
            u = require_write(request)
            from services import comb_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_combs, route_name="api_status_combs", request_method="POST", renderer="json")

        def _list_extracts(request):
            require_login(request)
            from services import extract_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_extracts, route_name="api_list_extracts", request_method="GET", renderer="json")

        def _sum_extracts(request):
            require_login(request)
            from services import extract_svc as svc
            return svc.summarize()
        config.add_view(_sum_extracts, route_name="api_sum_extracts", request_method="GET", renderer="json")

        def _create_extracts(request):
            u = require_write(request)
            from services import extract_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_extracts, route_name="api_create_extracts", request_method="POST", renderer="json")

        def _status_extracts(request):
            u = require_write(request)
            from services import extract_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_extracts, route_name="api_status_extracts", request_method="POST", renderer="json")

        def _list_moistures(request):
            require_login(request)
            from services import moisture_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_moistures, route_name="api_list_moistures", request_method="GET", renderer="json")

        def _sum_moistures(request):
            require_login(request)
            from services import moisture_svc as svc
            return svc.summarize()
        config.add_view(_sum_moistures, route_name="api_sum_moistures", request_method="GET", renderer="json")

        def _create_moistures(request):
            u = require_write(request)
            from services import moisture_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_moistures, route_name="api_create_moistures", request_method="POST", renderer="json")

        def _status_moistures(request):
            u = require_write(request)
            from services import moisture_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_moistures, route_name="api_status_moistures", request_method="POST", renderer="json")

        def _list_adulterations(request):
            require_login(request)
            from services import adulteration_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_adulterations, route_name="api_list_adulterations", request_method="GET", renderer="json")

        def _sum_adulterations(request):
            require_login(request)
            from services import adulteration_svc as svc
            return svc.summarize()
        config.add_view(_sum_adulterations, route_name="api_sum_adulterations", request_method="GET", renderer="json")

        def _create_adulterations(request):
            u = require_write(request)
            from services import adulteration_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_adulterations, route_name="api_create_adulterations", request_method="POST", renderer="json")

        def _status_adulterations(request):
            u = require_write(request)
            from services import adulteration_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_adulterations, route_name="api_status_adulterations", request_method="POST", renderer="json")

        def _list_fills(request):
            require_login(request)
            from services import fill_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_fills, route_name="api_list_fills", request_method="GET", renderer="json")

        def _sum_fills(request):
            require_login(request)
            from services import fill_svc as svc
            return svc.summarize()
        config.add_view(_sum_fills, route_name="api_sum_fills", request_method="GET", renderer="json")

        def _create_fills(request):
            u = require_write(request)
            from services import fill_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_fills, route_name="api_create_fills", request_method="POST", renderer="json")

        def _status_fills(request):
            u = require_write(request)
            from services import fill_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_fills, route_name="api_status_fills", request_method="POST", renderer="json")

        def _list_labels(request):
            require_login(request)
            from services import label_svc as svc
            return {"items": svc.list_items()}
        config.add_view(_list_labels, route_name="api_list_labels", request_method="GET", renderer="json")

        def _sum_labels(request):
            require_login(request)
            from services import label_svc as svc
            return svc.summarize()
        config.add_view(_sum_labels, route_name="api_sum_labels", request_method="GET", renderer="json")

        def _create_labels(request):
            u = require_write(request)
            from services import label_svc as svc
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.create_item(body, u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_create_labels, route_name="api_create_labels", request_method="POST", renderer="json")

        def _status_labels(request):
            u = require_write(request)
            from services import label_svc as svc
            item_id = int(request.matchdict["item_id"])
            body = request.json_body if isinstance(request.json_body, dict) else {}
            try:
                item = svc.update_status(item_id, str(body.get("status") or ""), u["username"])
            except ValueError as e:
                request.response.status = 400
                return {"error": str(e)}
            return {"item": item}
        config.add_view(_status_labels, route_name="api_status_labels", request_method="POST", renderer="json")


        def _page_hives(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "hives.html"), request=request)
        config.add_view(_page_hives, route_name="page_hives", request_method="GET")

        def _page_harvests(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "harvests.html"), request=request)
        config.add_view(_page_harvests, route_name="page_harvests", request_method="GET")

        def _page_combs(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "combs.html"), request=request)
        config.add_view(_page_combs, route_name="page_combs", request_method="GET")

        def _page_extracts(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "extracts.html"), request=request)
        config.add_view(_page_extracts, route_name="page_extracts", request_method="GET")

        def _page_moistures(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "moistures.html"), request=request)
        config.add_view(_page_moistures, route_name="page_moistures", request_method="GET")

        def _page_adulterations(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "adulterations.html"), request=request)
        config.add_view(_page_adulterations, route_name="page_adulterations", request_method="GET")

        def _page_fills(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "fills.html"), request=request)
        config.add_view(_page_fills, route_name="page_fills", request_method="GET")

        def _page_labels(request):
            if not current_user(request):
                raise HTTPFound(location="/login")
            return FileResponse(str(FRONTEND / "labels.html"), request=request)
        config.add_view(_page_labels, route_name="page_labels", request_method="GET")

        return config.make_wsgi_app()
