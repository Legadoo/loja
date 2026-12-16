import logging
import re

_QUERY=re.compile(r"(/conta/discord/retorno/)\?[^\s\"]+")

def _clean(value):
    return _QUERY.sub(r"\1?[omitido]",value) if isinstance(value,str) else value

class RedactDiscordCallback(logging.Filter):
    def filter(self,record):
        record.msg=_clean(record.msg)
        if isinstance(record.args,tuple):
            record.args=tuple(_clean(a) for a in record.args)
        return True
