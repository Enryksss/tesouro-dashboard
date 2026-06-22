from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    CACHE_TTL: int = 300
    DATA_REFRESH_MINUTES: int = 5

    # BCB Open Data API
    BCB_SELIC_URL: str = (
        "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json"
    )
    BCB_IPCA_URL: str = (
        "https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados/ultimos/12?formato=json"
    )
    BCB_FOCUS_URL: str = (
        "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
        "ExpectativaMercadoTop5Anuais?%24filter=Indicador%20eq%20'Selic'%20and%20"
        "Suavizado%20eq%20'S'&%24top=5&%24format=json"
    )
    TESOURO_PRECOS_URL: str = (
        "https://www.tesourodireto.com.br/json/br/com/b3/tesourodireto/enums/"
        "BrCom.B3.TesouroDireto.Enum.js"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
