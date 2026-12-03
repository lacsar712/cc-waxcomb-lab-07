# -*- coding: utf-8 -*-
from __future__ import annotations
from pyramid.httpexceptions import HTTPForbidden, HTTPUnauthorized
from auth import user_of


def token_from_request(request) -> str | None:
    return request.cookies.get("waxcomb_session") or request.headers.get("X-Waxcomb-Token")


def current_user(request):
    return user_of(token_from_request(request))


def require_login(request):
    u = current_user(request)
    if not u:
        raise HTTPUnauthorized()
    return u


def require_write(request):
    u = require_login(request)
    if u.get("role") != "dispatcher":
        raise HTTPForbidden()
    return u
