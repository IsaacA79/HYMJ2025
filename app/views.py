
import warnings
import json, uuid
import pandas as pd
import numpy as np
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseNotAllowed, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from urllib.parse import quote

CSV_PATH = getattr(settings, "CSV_PATH", "HYMJ_2024.csv")
ID_COL = "_id"

# Catálogos (solo se usan si existen en el CSV)
CATEGORICOS = [
    "Nombre de preferenciá", "Nombre de preferencia\xa0",  # por si viene con NBSP
    "Unidad", "Alumno(a) potencial de seminario", "Asignación de clase",
    "Asiste a seminario", "Es converso", "Estado de la recomendación para el templo",
    "Estado de seminario", "Oficio en el sacerdocio", "Sacerdocio", "Sexo",
    "Tiene hermanas ministrantes", "Tiene hermanos ministrantes",
    "Tipo de la recomendación para el templo",
]
FECHAS = [
    "Fecha de la confirmación", "Fecha de la ordenación",
    "Fecha de llegada a la unidad", "Fecha de vencimiento de la recomendación para el templo",
]
NUMERICAS = ["Año de nacimiento", "Edad"]

def _load_df():
    try:
        df = pd.read_csv(CSV_PATH)
    except UnicodeDecodeError:
        df = pd.read_csv(CSV_PATH, encoding="latin-1")
    # ID estable
    if ID_COL not in df.columns:
        df[ID_COL] = [str(uuid.uuid4()) for _ in range(len(df))]
        _save_df(df)
    return df

def _save_df(df: pd.DataFrame):
    df.to_csv(CSV_PATH, index=False)

def _to_records(df: pd.DataFrame):
    """DataFrame -> list[dict] sin NaN/inf (NaN -> null) y sin FutureWarning."""
    s = df.replace([np.inf, -np.inf], np.nan)
    # Evita el FutureWarning de downcasting
    s = s.infer_objects(copy=False)
    return json.loads(s.to_json(orient="records", date_format="iso"))


def _apply_filters(df: pd.DataFrame, request):
    # Unidad (igualdad exacta)
    unidad = (request.GET.get("unidad") or "").strip()
    if unidad and "Unidad" in df.columns:
        df = df[df["Unidad"].astype(str) == unidad]

    # Sexo (igualdad exacta)
    sexo = (request.GET.get("sexo") or "").strip()
    if sexo and "Sexo" in df.columns:
        df = df[df["Sexo"].astype(str) == sexo]

    # Rango de edad
    if "Edad" in df.columns:
        s = pd.to_numeric(df["Edad"], errors="coerce")
        min_edad = request.GET.get("min_edad")
        max_edad = request.GET.get("max_edad")
        if min_edad not in (None, "",):
            s = s[s >= float(min_edad)]
        if max_edad not in (None, "",):
            s = s[s <= float(max_edad)]
        df = df.loc[s.index]
    return df

def _parse_date_series(series: pd.Series) -> pd.Series:
    """Intenta formatos comunes; si no, cae a dayfirst con warning silenciado."""
    if series.dtype.kind in ("M", "m"):  # ya datetime
        return series

    # Prueba formatos típicos (ajusta si usas otro)
    formatos = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y")
    for fmt in formatos:
        s = pd.to_datetime(series, format=fmt, errors="coerce")
        # Si al menos 60% matchea, nos quedamos con este formato
        if s.notna().mean() >= 0.6:
            return s

    # Fallback con dayfirst, pero sin spamear warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        s = pd.to_datetime(series, errors="coerce", dayfirst=True)
    return s


def _dist_categoria(df, columna, top=15):
    if columna not in df.columns:
        return []
    vc = df[columna].fillna("Sin dato").astype(str).value_counts().head(top)
    return [{"label": k, "value": int(v)} for k, v in vc.items()]

def _serie_mensual(df, col_fecha):
    if col_fecha not in df.columns:
        return []
    s = _parse_date_series(df[col_fecha])
    grp = s.dt.to_period("M").value_counts().sort_index()
    return [{"label": str(k), "value": int(v)} for k, v in grp.items()]


@csrf_exempt
def records_list_create(request):
    if request.method == "GET":
        df = _load_df()
        df = _apply_filters(df, request)

        q = (request.GET.get("q") or "").strip().lower()
        limit = int(request.GET.get("limit", "50"))
        offset = int(request.GET.get("offset", "0"))

        if q:
            mask = pd.Series(False, index=df.index)
            for c in df.columns:
                mask = mask | df[c].astype(str).str.lower().str.contains(q, na=False)
            df = df[mask]

        total = int(len(df))
        page = df.iloc[offset: offset + limit]
        return JsonResponse({"total": total, "items": _to_records(page)}, json_dumps_params={"allow_nan": False})

    if request.method == "POST":
        try:
            payload = json.loads(request.body.decode("utf-8"))
        except Exception:
            return HttpResponseBadRequest("JSON inválido")

        df = _load_df()

        # crea columnas nuevas si no existen
        for k in payload.keys():
            if k not in df.columns and k != ID_COL:
                df[k] = None

        new_row = {}
        for c in df.columns:
            if c == ID_COL:
                new_row[c] = str(uuid.uuid4())
            else:
                new_row[c] = payload.get(c, None)

        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        _save_df(df)

        item_json = _to_records(pd.DataFrame([new_row]))[0]
        return JsonResponse({"ok": True, "id": new_row[ID_COL], "item": item_json}, json_dumps_params={"allow_nan": False})

    return HttpResponseNotAllowed(["GET", "POST"])

@csrf_exempt
def records_update_delete(request, rid: str):
    if request.method not in ["PUT", "DELETE"]:
        return HttpResponseNotAllowed(["PUT", "DELETE"])

    df = _load_df()
    idx = df.index[df[ID_COL] == rid]
    if len(idx) == 0:
        return HttpResponseBadRequest("ID no encontrado")
    i = idx[0]

    if request.method == "PUT":
        try:
            payload = json.loads(request.body.decode("utf-8"))
        except Exception:
            return HttpResponseBadRequest("JSON inválido")

        for k, v in payload.items():
            if k == ID_COL:
                continue
            if k not in df.columns:
                df[k] = None
            df.at[i, k] = v

        _save_df(df)
        return JsonResponse({"ok": True}, json_dumps_params={"allow_nan": False})

    if request.method == "DELETE":
        df = df.drop(index=i)
        _save_df(df)
        return JsonResponse({"ok": True}, json_dumps_params={"allow_nan": False})

def metrics(request):
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    df = _load_df()
    df = _apply_filters(df, request)

    # indicador categórico (para barras)
    indicador = request.GET.get("indicador") or "Unidad"
    # si no existe en CSV, intenta la variante NBSP del nombre
    if indicador not in df.columns and indicador == "Nombre de preferenciá" and "Nombre de preferencia\xa0" in df.columns:
        indicador = "Nombre de preferencia\xa0"
    dist = _dist_categoria(df, indicador, top=15)

    # indicador de fecha (para línea mensual)
    indicador_fecha = request.GET.get("indicador_fecha") or "Fecha de llegada a la unidad"
    serie = _serie_mensual(df, indicador_fecha)

    # otras distribuciones útiles
    dist_sexo = _dist_categoria(df, "Sexo")
    dist_es_converso = _dist_categoria(df, "Es converso")

    # opciones para los selects del frontend (solo las que existan en CSV)
    opciones_unidad = sorted(df["Unidad"].dropna().astype(str).unique().tolist()) if "Unidad" in df.columns else []
    opciones_sexo = sorted(df["Sexo"].dropna().astype(str).unique().tolist()) if "Sexo" in df.columns else []
    categoricos_disp = [c for c in CATEGORICOS if c in df.columns]
    fechas_disp = [f for f in FECHAS if f in df.columns]

    return JsonResponse({
        "indicador": indicador,
        "distribucion": dist,
        "indicador_fecha": indicador_fecha,
        "serie_mensual": serie,
        "dist_sexo": dist_sexo,
        "dist_es_converso": dist_es_converso,
        "opciones": {
            "unidad": opciones_unidad,
            "sexo": opciones_sexo,
            "categoricos": categoricos_disp,
            "fechas": fechas_disp,
        },
    }, json_dumps_params={"allow_nan": False})

def export_csv(request):
    """Descarga CSV con los mismos filtros (y búsqueda q) aplicados."""
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    df = _load_df()
    df = _apply_filters(df, request)

    q = (request.GET.get("q") or "").strip().lower()
    if q:
        mask = pd.Series(False, index=df.index)
        for c in df.columns:
            mask = mask | df[c].astype(str).str.lower().str.contains(q, na=False)
        df = df[mask]

    # Reordenamos columnas: que _id vaya al final
    cols = [c for c in df.columns if c != ID_COL] + [ID_COL] if ID_COL in df.columns else df.columns.tolist()
    df = df[cols]

    csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
    resp = HttpResponse(csv_bytes, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{quote("export_filtrado.csv")}"'
    return resp
