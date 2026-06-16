"""Gestione autenticazione OnlyFans."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import random
import time
from pathlib import Path
from typing import Any

from config import AUTH_FILE, DEFAULT_USER_AGENT

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """Errore di autenticazione."""


def generate_x_bc(user_agent: str | None = None) -> str:
    """Genera token x-bc (fallback se non disponibile dal browser)."""
    ua = user_agent or DEFAULT_USER_AGENT
    parts = [
        int(time.time() * 1000),
        int(1e12 * random.random()),
        int(1e12 * random.random()),
        ua,
    ]
    msg = ".".join(
        base64.b64encode(str(part).encode("utf-8")).decode("utf-8") for part in parts
    )
    return hashlib.sha1(msg.encode("utf-8"), usedforsecurity=False).hexdigest()


def auth_to_ultima(auth: dict[str, Any]) -> dict[str, Any]:
    """Converte auth.json locale nel formato UltimaScraperAPI."""
    auth_id = int(auth["auth_id"])
    parts = [f"sess={auth['sess']}", f"auth_id={auth['auth_id']}"]
    auth_uid = auth.get("auth_uid_") or auth.get("auth_uid") or ""
    if auth_uid:
        parts.append(f"auth_uid_={auth_uid}")
    return {
        "id": auth_id,
        "cookie": "; ".join(parts),
        "user_agent": auth["user_agent"],
        "x_bc": auth.get("x-bc") or auth.get("x_bc", ""),
    }


def save_auth(auth_data: dict[str, Any], path: Path | None = None) -> None:
    """Salva credenziali in auth.json."""
    target = path or AUTH_FILE
    payload = {"auth": auth_data}
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    logger.info("Credenziali salvate in %s", target)


def load_auth(path: Path | None = None) -> dict[str, Any]:
    """Carica credenziali da auth.json."""
    target = path or AUTH_FILE
    if not target.exists():
        raise AuthError(
            f"File auth non trovato: {target}\n"
            "Esegui 'of-dl login' per configurare l'autenticazione."
        )
    with target.open(encoding="utf-8") as fh:
        data = json.load(fh)
    auth = data.get("auth", data)
    required = ("sess", "auth_id", "user_agent")
    missing = [key for key in required if not auth.get(key)]
    if missing:
        raise AuthError(f"Campi auth mancanti: {', '.join(missing)}")
    if not (auth.get("x-bc") or auth.get("x_bc")):
        raise AuthError("Campo x-bc mancante (obbligatorio per OnlyFans)")
    return auth


def interactive_login(path: Path | None = None) -> dict[str, Any]:
    """Guida interattiva per configurare auth.json."""
    print("\n=== Configurazione autenticazione OnlyFans ===\n")
    print("Apri DevTools (F12) → Network → XHR, ricarica OnlyFans.")
    print("Clicca su 'init' o una richiesta API e copia i valori.\n")

    sess = input("sess (cookie): ").strip()
    auth_id = input("auth_id (cookie): ").strip()
    auth_uid = input("auth_uid_ (lascia vuoto se non usi 2FA): ").strip()
    user_agent = input(f"User-Agent [{DEFAULT_USER_AGENT[:40]}...]: ").strip()
    print("\nPer x-bc (OBBLIGATORIO):")
    print("  DevTools → Network → richiesta 'init' o 'users/me' → Request Headers → x-bc")
    print("  Oppure: Application → Local Storage → bcTokenSha\n")
    x_bc = input("x-bc (header): ").strip()

    if not user_agent:
        user_agent = DEFAULT_USER_AGENT
    if not x_bc:
        print("\n[ATTENZIONE] x-bc mancante: le richieste API verranno bloccate (403).")
        x_bc = generate_x_bc(user_agent)

    auth_data = {
        "sess": sess,
        "auth_id": auth_id,
        "auth_uid_": auth_uid,
        "user_agent": user_agent,
        "x-bc": x_bc,
    }
    save_auth(auth_data, path)
    return auth_data


def validate_auth(auth: dict[str, Any] | None = None) -> bool:
    """Verifica sessione tramite UltimaScraperAPI."""
    from of_session import OFSession, run_async

    session = OFSession()
    try:
        if auth:
            run_async(session.connect(auth=auth))
        else:
            run_async(session.connect())
        return True
    except Exception:
        return False
    finally:
        run_async(session.close())
