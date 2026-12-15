from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
)

Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Preference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Avatar = Literal["orbit", "comet", "nova", "eclipse"]
AgeLimit = Literal["all", "teen", "adult"]
Pin = Annotated[str, StringConstraints(pattern=r"^\d{4,8}$")]


class PasswordInput(BaseModel):
    password: Password

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if (
            not password.strip()
            or len(set(password)) < 4
            or password.casefold()
            in {
                "password12345",
                "123456789012",
                "qwertyuiop123",
            }
        ):
            raise ValueError("Choose a less predictable password")
        return value


class RegisterInput(PasswordInput):
    email: EmailStr
    display_name: Name


class LoginInput(BaseModel):
    email: EmailStr
    password: Annotated[SecretStr, Field(max_length=128)]


class ConfirmInput(BaseModel):
    password: Annotated[SecretStr, Field(max_length=128)]


class EmailInput(BaseModel):
    email: EmailStr


class ResetInput(PasswordInput):
    token: Annotated[SecretStr, Field(min_length=30, max_length=100)]


class ProfileInput(BaseModel):
    display_name: Name
    avatar: Avatar = "orbit"
    languages: Annotated[list[Preference], Field(max_length=12)] = Field(default_factory=list)
    genres: Annotated[list[Preference], Field(max_length=20)] = Field(default_factory=list)
    age_limit: AgeLimit = "adult"
    pin: Pin | None = None
    account_password: Annotated[SecretStr, Field(max_length=128)]


class ProfilePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    display_name: str
    avatar: Avatar
    languages: list[str]
    genres: list[str]
    age_limit: AgeLimit
    has_pin: bool


class PinInput(BaseModel):
    pin: Pin


class SessionPublic(BaseModel):
    id: str
    device: str
    created_at: datetime
    expires_at: datetime
    current: bool


class AccountPublic(BaseModel):
    id: str
    email: str
    role: str
    permissions: list[str]
