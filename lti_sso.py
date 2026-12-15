"""SSO desde Atenea para los paneles Streamlit (mejora 01, S5).

La API redirige con ?code=<código de un solo uso>; aquí se cambia por el token con
POST /lti/exchange y se borra de la URL. El JWT ya no aparece en la barra de direcciones,
el historial, los logs del proxy ni la cabecera Referer.
"""
import json
import urllib.error
import urllib.parse
import urllib.request


def resolve_lti_token(base_url: str, params) -> str | None:
    """Devuelve el token de sesión a partir de los parámetros de la URL (o None)."""
    code = params.get("code")
    if code:
        try:
            del params["code"]  # que no se quede en la URL
        except KeyError:
            pass
        body = urllib.parse.urlencode({"code": code}).encode()
        req = urllib.request.Request(f"{base_url}/lti/exchange", data=body, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=12) as response:
                return json.loads(response.read().decode()).get("access_token")
        except (urllib.error.URLError, ValueError):
            return None
    # Compatibilidad temporal con enlaces antiguos (?token=). Quitar cuando no queden.
    return params.get("token")
