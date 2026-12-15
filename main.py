import os
import hashlib
from datetime import datetime, timedelta
from typing import List

import psycopg2
from psycopg2.extras import RealDictCursor
import jwt
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

load_dotenv(override=True)

DATABASE_URL = os.getenv("DATABASE_URL")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME")

CLAVE_SECRETA = os.getenv("CLAVE_SECRETA", "mi_clave_secreta_2026")
ALGORITHM = "HS256"

app = FastAPI()
security = HTTPBearer()


def get_connection():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        dbname=DB_NAME,
        cursor_factory=RealDictCursor,
    )


class LoginRequest(BaseModel):
    username: str
    password: str


class MatricesRequest(BaseModel):
    matriz_a: List[List[float]]
    matriz_b: List[List[float]]


def generar_token(username):
    expira = datetime.utcnow() + timedelta(hours=2)
    datos = {"sub": username, "exp": expira}
    return jwt.encode(datos, CLAVE_SECRETA, algorithm=ALGORITHM)


def obtener_usuario(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, CLAVE_SECRETA, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Token invalido")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirado")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token invalido")

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, username FROM usuarios WHERE username = %s", (username,))
            user = cursor.fetchone()
            if not user:
                raise HTTPException(status_code=401, detail="Usuario no encontrado")
            return user
    finally:
        conn.close()


@app.get("/")
def root():
    return {"mensaje": "API de multiplicacion de matrices"}


@app.post("/login/")
def login(datos: LoginRequest):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, username, password FROM usuarios WHERE username = %s", (datos.username,))
            user = cursor.fetchone()
    finally:
        conn.close()

    clave_md5 = hashlib.md5(datos.password.encode()).hexdigest()

    if not user or clave_md5 != user["password"]:
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")

    token = generar_token(user["username"])
    return {"access_token": token, "token_type": "bearer"}


@app.get("/credenciales")
def credenciales(usuario: dict = Depends(obtener_usuario)):
    return {
        "id": usuario["id"],
        "username": usuario["username"],
    }


@app.post("/multiplica")
def multiplica(datos: MatricesRequest, usuario: dict = Depends(obtener_usuario)):
    a = datos.matriz_a
    b = datos.matriz_b

    if len(a) == 0 or len(b) == 0 or len(a[0]) == 0 or len(b[0]) == 0:
        raise HTTPException(status_code=400, detail="Las matrices no pueden estar vacias")

    filas_a = len(a)
    cols_a = len(a[0])
    filas_b = len(b)
    cols_b = len(b[0])

    for fila in a:
        if len(fila) != cols_a:
            raise HTTPException(status_code=400, detail="Matriz A invalida")
    for fila in b:
        if len(fila) != cols_b:
            raise HTTPException(status_code=400, detail="Matriz B invalida")

    if cols_a != filas_b:
        raise HTTPException(status_code=400, detail="Las matrices no son compatibles para multiplicar")

    resultado = []
    for i in range(filas_a):
        fila = []
        for j in range(cols_b):
            suma = 0
            for k in range(cols_a):
                suma += a[i][k] * b[k][j]
            fila.append(suma)
        resultado.append(fila)

    return {
        "resultado": resultado,
    }
