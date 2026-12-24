import os
import re
import sqlite3
from datetime import datetime

CAMADA_PERIMETRO = "PERIMETRO_IMOVEL"
CAMADA_LIMITES = "LIMITES_IMOVEL"
CAMADA_VERTICES = "VERTICES_IMOVEL"

CAMPOS_CODIGO = ("codigo", "vertice", "nome", "ponto")
CAMPOS_ALTITUDE = ("altitude", "cota", "z", "h")
CAMPOS_CONFRONTANTE = ("confrontante", "obs", "observacao")


def obter_caminho_banco(base_dir=None):
    raiz = base_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pasta_dados = os.path.join(raiz, "dados")
    os.makedirs(pasta_dados, exist_ok=True)
    return os.path.join(pasta_dados, "controle_vertices.db")


def conectar(db_path=None):
    caminho = db_path or obter_caminho_banco()
    conn = sqlite3.connect(caminho)
    conn.row_factory = sqlite3.Row
    inicializar_banco(conn)
    return conn


def inicializar_banco(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS vertices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT NOT NULL UNIQUE,
            tipo TEXT DEFAULT 'V',
            altitude REAL,
            confrontante TEXT DEFAULT '',
            lon REAL,
            lat REAL,
            este REAL,
            norte REAL,
            epsg_utm TEXT DEFAULT '',
            atualizado_em TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_vertices_codigo ON vertices(codigo)"
    )
    conn.commit()


def _valor_primeiro_campo(feature, candidatos, padrao=None):
    nomes = {f.name().lower(): f.name() for f in feature.fields()}
    for cand in candidatos:
        real = nomes.get(cand.lower())
        if real is not None:
            val = feature[real]
            if val is not None and str(val).strip() not in ("", "NULL", "None"):
                return val
    return padrao


def ler_codigo_vertice(feature, padrao=""):
    val = _valor_primeiro_campo(feature, CAMPOS_CODIGO, padrao)
    return str(val).strip() if val is not None else padrao


def ler_altitude_vertice(feature, padrao=None):
    val = _valor_primeiro_campo(feature, CAMPOS_ALTITUDE, padrao)
    if val is None:
        return padrao
    try:
        return float(str(val).replace(",", "."))
    except (TypeError, ValueError):
        return padrao


def ler_confrontante_vertice(feature, padrao=""):
    val = _valor_primeiro_campo(feature, CAMPOS_CONFRONTANTE, padrao)
    return str(val).strip() if val is not None else padrao


def campo_codigo_na_camada(layer):
    nomes = {f.name().lower(): f.name() for f in layer.fields()}
    for cand in CAMPOS_CODIGO:
        if cand in nomes:
            return nomes[cand]
    return None


def gravar_codigo_vertice(layer, fid, novo_codigo):
    campo = campo_codigo_na_camada(layer)
    if not campo:
        return False
    idx = layer.fields().indexOf(campo)
    if idx < 0:
        return False
    iniciou_edicao = False
    if not layer.isEditable():
        iniciou_edicao = layer.startEditing()
    ok = layer.changeAttributeValue(fid, idx, str(novo_codigo).strip())
    if iniciou_edicao:
        layer.commitChanges()
    return bool(ok)


def gerar_proximo_codigo(prefixo="V", db_path=None):
    padrao = re.compile(rf"^{re.escape(prefixo)}-?(\d+)$", re.IGNORECASE)
    maior = 0
    with conectar(db_path) as conn:
        for row in conn.execute("SELECT codigo FROM vertices"):
            m = padrao.match(str(row["codigo"]).strip())
            if m:
                maior = max(maior, int(m.group(1)))
    return f"{prefixo}-{maior + 1:04d}"


def salvar_vertices(registros, db_path=None):
    agora = datetime.now().isoformat(timespec="seconds")
    with conectar(db_path) as conn:
        for item in registros:
            codigo = str(item.get("codigo", "")).strip()
            if not codigo:
                continue
            conn.execute(
                """
                INSERT INTO vertices (
                    codigo, tipo, altitude, confrontante,
                    lon, lat, este, norte, epsg_utm, atualizado_em
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(codigo) DO UPDATE SET
                    tipo = excluded.tipo,
                    altitude = excluded.altitude,
                    confrontante = excluded.confrontante,
                    lon = excluded.lon,
                    lat = excluded.lat,
                    este = excluded.este,
                    norte = excluded.norte,
                    epsg_utm = excluded.epsg_utm,
                    atualizado_em = excluded.atualizado_em
                """,
                (
                    codigo,
                    str(item.get("tipo", "V") or "V").strip(),
                    item.get("altitude"),
                    str(item.get("confrontante", "") or "").strip(),
                    item.get("lon"),
                    item.get("lat"),
                    item.get("este"),
                    item.get("norte"),
                    str(item.get("epsg_utm", "") or "").strip(),
                    agora,
                ),
            )
        conn.commit()


def listar_vertices(db_path=None):
    with conectar(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM vertices ORDER BY codigo ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def renomear_codigo(codigo_antigo, codigo_novo, db_path=None):
    antigo = str(codigo_antigo).strip()
    novo = str(codigo_novo).strip()
    if not antigo or not novo:
        return False
    agora = datetime.now().isoformat(timespec="seconds")
    with conectar(db_path) as conn:
        cur = conn.execute(
            "UPDATE vertices SET codigo = ?, atualizado_em = ? WHERE codigo = ?",
            (novo, agora, antigo),
        )
        conn.commit()
        return cur.rowcount > 0


def _ler_altitude_feicao(ft):
    alvos = ("altitude", "cota_z", "cota", "alt", "z", "elevacao", "elevação", "elev", "h")
    nomes = [f.name() for f in ft.fields()]
    for alvo in alvos:
        for nm in nomes:
            if nm.strip().lower() == alvo:
                val = ft[nm]
                if val is not None and str(val).strip() not in ("", "NULL", "None"):
                    try:
                        return float(str(val).replace(",", "."))
                    except ValueError:
                        pass
    g = ft.geometry()
    if g and not g.isEmpty():
        v = g.constGet()
        if hasattr(v, "z"):
            try:
                zv = float(v.z())
                if zv == zv and zv != 0.0:
                    return zv
            except Exception:
                pass
    return None

def sincronizar_de_camada(layer, db_path=None):
    if layer is None or not layer.isValid():
        return 0
    lote = []
    for feat in layer.getFeatures():
        codigo = ler_codigo_vertice(feat)
        if not codigo:
            continue
        geom = feat.geometry()
        x = y = None
        if geom and not geom.isEmpty():
            pt = geom.asMultiPoint()[0] if geom.isMultipart() else geom.asPoint()
            x, y = pt.x(), pt.y()
        auth = layer.crs().authid() if layer.crs().isValid() else ""
        is_geo = auth in ("EPSG:4674", "EPSG:4326")
        lote.append(
            {
                "codigo": codigo,
                "altitude": ler_altitude_vertice(feat),
                "confrontante": ler_confrontante_vertice(feat),
                "lon": x if is_geo else None,
                "lat": y if is_geo else None,
                "este": None if is_geo else x,
                "norte": None if is_geo else y,
                "epsg_utm": "" if is_geo else auth,
            }
        )
    salvar_vertices(lote, db_path=db_path)
    return len(lote)
