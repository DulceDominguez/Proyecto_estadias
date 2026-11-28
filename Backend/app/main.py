from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import date, time
from pydantic import BaseModel
import re
from app.database import get_db
import app.models as models
from dotenv import load_dotenv
import os
from datetime import datetime, timedelta
from jose import jwt
load_dotenv()

SECRET_KEY=os.getenv("SECRET_KEY")
ALGORITHM="HS256"

app = FastAPI(title="Sistema de Agenda Dental", version="1.0")

origins = [
    "http://localhost:5173",
    "https://static-server-ortholife.onrender.com",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

origins = [
    "http://localhost:5173",  # El puerto habitual de Vite/React
    "http://127.0.0.1:5173",
]

# Configuración de CORS para React
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- ESQUEMAS PYDANTIC ---

#pacientes#
class PacienteUpdate(BaseModel):
    nombre: str | None = None
    fecha_nacimiento: date | None = None
    telefono: str | None = None
    edad: str | None = None

class PacienteCreate(BaseModel):
    nombre: str
    telefono: str | None = None
    edad: int | str | None = None
#citas#
class CitaCreate(BaseModel):
    id_paciente: int
    id_odontologo: int
    id_tratamiento: int
    fecha: date
    hora_inicio: time
    hora_fin:time
    estatus: str = "Pendiente"
    notas: str | None = None

class CitaUpdate(BaseModel):
    id_odontologo: int | None = None
    id_tratamiento: int | None = None
    fecha: date | None = None
    hora_inicio: time | None = None
    estatus: str | None = None
    notas: str | None = None
    hora_fin:time | None = None


class LoginRequest(BaseModel):
    correo:str
    contrasena_hash:str

class newUsuario(BaseModel):
    nombre:str
    correo:str
    contrasena_hash:str


# --- RUTAS PRINCIPALES ---

@app.get("/")
def leer_raiz():
    return {"mensaje": "¡El backend del sistema dental está funcionando correctamente!"}

@app.post("/login")
def iniciar_sesion(datos:LoginRequest,db:Session=Depends(get_db)):
    usuario=db.query(models.Usuario).filter(models.Usuario.correo==datos.correo).first()
    if not usuario:
        raise HTTPException(
            status_code=401,
            detail="El correo electronico no esta registrado"
        )

    if usuario.contrasena_hash != datos.contrasena_hash:
        raise HTTPException(
            status_code=401,
            detail="Contraseña incorrecta"
        )

    tiempo_expiracion=datetime.utcnow()+timedelta(minutes=60)
    payload={
        "sub":str(usuario.id),
        "correo":usuario.correo,
        "nombre":usuario.nombre,
        "exp":tiempo_expiracion
    }

    token_jwt=jwt.encode(payload,SECRET_KEY,algorithm=ALGORITHM)


    return{
        "mensaje":"¡Inicio de sesion exitoso",
        "access_token":token_jwt,
        "token_type":"bearer"
    }

@app.post("/usuarios")
def crear_usuario(usuario:newUsuario,db:Session=Depends(get_db)):
    try:
        nuevo_usuario=models.Usuario(
            nombre=usuario.nombre,
            correo=usuario.correo,
            contrasena_hash=usuario.contrasena_hash
        )
        db.add(nuevo_usuario)
        db.commit()
        db.refresh(nuevo_usuario)

        return{"mensaje":"¡Usuario registrado con éxito!"}
    except Exception as e:
        db.rollback()
        print("--- ERROR EXACTO ---", str(e))
        raise HTTPException(status_code=400,detail=str(e))

@app.get("/test-db")
def probar_conexion_db(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"estado": "Conexión a PostgreSQL exitosa"}
    except Exception as e:
        return {"estado": "Error de conexión", "detalles": str(e)}


# --- ENDPOINTS GET ---
#ODONTOLOGOS#
@app.get("/odontologos")
def obtener_odontologos(db: Session = Depends(get_db)):
    return db.query(models.Odontologo).all()

#PACIENTES#
@app.get("/pacientes")
def obtener_pacientes(db: Session = Depends(get_db)):
    pacientes = db.query(models.Paciente).all()
    lista = []
    for p in pacientes:
        p_id = getattr(p, 'id_paciente', getattr(p, 'id', None))
        
        citas_paciente = db.query(models.Cita).filter(models.Cita.paciente_id == p_id).all()
        
        citas_activas = []
        citas_canceladas = []
        lista_notas = []
        
        for c in citas_paciente:
            tratamiento = db.query(models.Tratamiento).get(c.tratamiento_id)
            
            obj_cita = {
                "fecha": str(c.fecha),
                "hora_inicio": str(c.hora_inicio)[:5],
                "servicio": tratamiento.nombre if tratamiento else "Consulta",
                "estado": c.estatus,
                "notas": c.notas or ""
            }
            
            if c.notas and c.notas.strip():
                lista_notas.append({
                    "fecha": str(c.fecha),
                    "servicio": tratamiento.nombre if tratamiento else "Consulta",
                    "texto": c.notas
                })
            
            if c.estatus and c.estatus.lower() in ["cancelada", "cancelado"]:
                citas_canceladas.append(obj_cita)
            else:
                citas_activas.append(obj_cita)

        # Obtenemos la edad directamente del campo de la base de datos
        edad_paciente = getattr(p, 'edad', None)
        
        lista.append({
            "id": p_id,
            "nombre": p.nombre,
            "telefono": p.telefono,
            "edad": str(edad_paciente) if edad_paciente is not None else "No especificada",
            "citas": citas_activas,
            "citasCanceladas": citas_canceladas,
            "notas": lista_notas
        })
    return lista

#TRATAMIENTOS#
@app.get("/tratamientos")
def obtener_tratamientos(db: Session = Depends(get_db)):
    return db.query(models.Tratamiento).all()

#CITAS#
@app.get("/citas")
def obtener_citas(db: Session = Depends(get_db)):
    citas = db.query(models.Cita).order_by(models.Cita.fecha.desc(), models.Cita.hora_inicio.desc()).all()

    lista_citas = []
    for c in citas:
        paciente = db.query(models.Paciente).get(c.paciente_id)
        odontologo = db.query(models.Odontologo).get(c.odontologo_id)
        tratamiento = db.query(models.Tratamiento).get(c.tratamiento_id)
        
        lista_citas.append({
            "id": c.id,
            "fecha": str(c.fecha),
            "hora_inicio": str(c.hora_inicio)[:5],
            "estatus": c.estatus,
            "notas": c.notas,
            "paciente": paciente.nombre if paciente else "Desconocido",
            "paciente_id": c.paciente_id,
            "odontologo": odontologo.nombre if odontologo else "Desconocido",
            "odontologo_id": c.odontologo_id,
            "tratamiento": tratamiento.nombre if tratamiento else "Desconocido",
            "tratamiento_id": c.tratamiento_id,
            "hora_fin": str(c.hora_fin)[:5]
        })
    return lista_citas

@app.get("/perfil")
def obtener_usuarios(db:Session=Depends (get_db)):
    usuarios=db.query(models.Usuario).all()
    lista_usuarios=[]
    for u in usuarios:
        lista_usuarios.append({
            "id":u.id,
            "correo":str(u.correo),
            "contrasena":str(u.contrasena),
            "nombre":str(u.nombre)
        })

    return lista_usuarios



@app.get("/calendario")
def obtener_citas_calendario(db:Session=Depends(get_db)):
    citas=db.query(models.Cita).all()
    lista_citas=[]
    for c in citas:
        paciente=db.query(models.Paciente).get(c.paciente_id)
        tratamiento=db.query(models.Tratamiento).get(c.tratamiento_id)
        odontologo=db.query(models.Odontologo).get(c.odontologo_id)


        lista_citas.append({
            "id":c.id,
            "fecha":str(c.fecha),
            "hora_inicio":str(c.hora_inicio)[:5],
            "paciente":paciente.nombre if paciente else "Desconocido",
            "paciente_id":c.paciente_id,
            "tratamiento":tratamiento.nombre if tratamiento else "Desconocido",
            "tratamiento_id":c.tratamiento_id,
            "odontologo":odontologo.nombre if odontologo else "Desconocido",
            "estatus":c.estatus,
            "notas": c.notas,
            "hora_fin":str(c.hora_fin)[:5]

        })
    return lista_citas
    




# --- ENDPOINTS POST ---
#PACIENTES#
@app.post("/pacientes")
def crear_paciente(paciente: PacienteCreate, db: Session = Depends(get_db)):
    try:
        edad_convertida = None
        if paciente.edad is not None:
            # Extraemos únicamente los números del texto (ej. de "39 años" saca "39")
            match_numeros = re.search(r'\d+', str(paciente.edad))
            if match_numeros:
                edad_convertida = int(match_numeros.group())

        nuevo_paciente = models.Paciente(
            nombre=paciente.nombre,
            telefono=paciente.telefono if paciente.telefono else None,
            edad=edad_convertida
        )
        
        db.add(nuevo_paciente)
        db.commit()
        db.refresh(nuevo_paciente)
        return {"mensaje": "¡Paciente registrado con éxito!", "paciente": nuevo_paciente}
    except Exception as e:
        db.rollback()
        print("--- ERROR REAL EN DB ---", str(e))
        raise HTTPException(status_code=400, detail=f"Error de base de datos: {str(e)}")
    
#CITAS#
@app.post("/citas")
def agendar_cita(cita: CitaCreate, db: Session = Depends(get_db)):
    try:
        nueva_cita = models.Cita(
            paciente_id=cita.id_paciente,
            odontologo_id=cita.id_odontologo,
            tratamiento_id=cita.id_tratamiento,
            fecha=cita.fecha,
            hora_inicio=cita.hora_inicio,
            estatus=cita.estatus,
            notas=cita.notas,
            hora_fin=cita.hora_fin
        )
        db.add(nueva_cita)
        db.commit()
        db.refresh(nueva_cita)
        return {"mensaje": "¡Cita agendada con éxito!", "cita": nueva_cita}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


# --- ENDPOINT PUT (EDITAR CITA) ---

@app.put("/citas/{cita_id}")
def actualizar_cita(cita_id: int, cita_data: CitaUpdate, db: Session = Depends(get_db)):
    cita = db.query(models.Cita).get(cita_id)
    if not cita:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    try:
        if cita_data.id_odontologo is not None:
            cita.odontologo_id = cita_data.id_odontologo
        if cita_data.id_tratamiento is not None:
            cita.tratamiento_id = cita_data.id_tratamiento
        if cita_data.fecha is not None:
            cita.fecha = cita_data.fecha
        if cita_data.hora_inicio is not None:
            cita.hora_inicio = cita_data.hora_inicio

        if cita_data.estatus is not None:
            # Traduce automáticamente si llega en femenino a masculino
            estatus_db = cita_data.estatus
            if estatus_db.lower() == "cancelada":
                estatus_db = "Cancelado"
            cita.estatus = estatus_db
        if cita_data.notas is not None:
            cita.notas = cita_data.notas
        if cita_data.hora_fin is not None:
            cita.hora_fin = cita_data.hora_fin

        db.commit()
        db.refresh(cita)
        return {"mensaje": "¡Cita actualizada con éxito!", "cita": cita}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

#--ENDPOINT PUT (EDITAR PACIENTE)--
@app.put("/pacientes/{paciente_id}")
def actualizar_paciente(paciente_id: int, paciente_data: PacienteUpdate, db: Session = Depends(get_db)):
    # Busca usando id_paciente o id según tu modelo
    pk_attr = models.Paciente.id_paciente if hasattr(models.Paciente, 'id_paciente') else models.Paciente.id
    paciente = db.query(models.Paciente).filter(pk_attr == paciente_id).first()
    
    if not paciente:
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    
    try:
        if paciente_data.nombre is not None:
            paciente.nombre = paciente_data.nombre
        if paciente_data.telefono is not None:
            paciente.telefono = paciente_data.telefono
        if paciente_data.edad is not None and hasattr(paciente, 'edad'):
            paciente.edad = paciente_data.edad

        db.commit()
        db.refresh(paciente)
        return {"mensaje": "¡Paciente actualizado con éxito!", "paciente": paciente}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


# --- ENDPOINT DELETE (ELIMINAR CITA) ---

@app.delete("/citas/{cita_id}")
def eliminar_cita(cita_id: int, db: Session = Depends(get_db)):
    cita = db.query(models.Cita).get(cita_id)
    if not cita:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    
    try:
        db.delete(cita)
        db.commit()
        return {"mensaje": "Cita eliminada correctamente"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

#PACIENTE#
@app.delete("/pacientes/{paciente_id}")
def eliminar_paciente(paciente_id: int, db: Session = Depends(get_db)):
    pk_attr = models.Paciente.id_paciente if hasattr(models.Paciente, 'id_paciente') else models.Paciente.id
    paciente = db.query(models.Paciente).filter(pk_attr == paciente_id).first()
    
    if not paciente:
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    
    try:
        db.delete(paciente)
        db.commit()
        return {"mensaje": "Paciente eliminado correctamente"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))