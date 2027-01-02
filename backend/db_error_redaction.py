"""Redaccion de los mensajes de error de PostgreSQL en los logs (issue #739).

El mensaje del driver puede llevar valores de fila (DETAIL, LINE, literales), asi que se deja solo
el SQLSTATE y los identificadores. No cambian las clases de las excepciones, orig ni pgcode.
"""

from sqlalchemy import event

_IDENTIFICADORES = (("constraint", "constraint_name"), ("table", "table_name"), ("column", "column_name"))


def _redact_db_error(context) -> None:
    """Sustituye el mensaje de un error con pgcode. Sin pgcode (conexion u otro driver) no hace nada."""
    orig = context.original_exception
    pgcode = getattr(orig, "pgcode", None)
    if not pgcode:
        return

    partes = [f"SQLSTATE {pgcode}"]
    for etiqueta, atributo in _IDENTIFICADORES:
        valor = getattr(orig.diag, atributo, None)
        if valor:
            partes.append(f"{etiqueta}={valor}")
    mensaje = " ".join(partes)

    orig.args = (mensaje,)
    if context.sqlalchemy_exception is not None:
        clase = type(orig)
        context.sqlalchemy_exception.args = (f"({clase.__module__}.{clase.__name__}) {mensaje}",)


def install_db_error_redaction(target_engine) -> None:
    """Registra la redaccion en los errores del motor indicado."""
    event.listen(target_engine, "handle_error", _redact_db_error)
