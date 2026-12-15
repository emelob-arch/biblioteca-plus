from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta
from pathlib import Path
import hashlib
import json
import re
from typing import Dict, List, Optional

RUTA_DATOS = Path(__file__).resolve().with_name("biblioteca_datos.json")
ANIO_MAXIMO_ENTREGA = 2026


def fecha_actual_str() -> str:
    # Devuelve la fecha y hora actuales formateadas para registros
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def generar_hash_contrasena(contrasena: str) -> str:
    # Genera el hash SHA-256 de una contraseña en texto plano
    return hashlib.sha256(contrasena.encode("utf-8")).hexdigest()


def validar_correo(correo: str) -> bool:
    # Verifica un formato básico de correo electrónico
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo.strip()) is not None


# --- Modelos de datos ---

@dataclass
class Libro:
    # Representa un libro del catálogo y su estado de préstamo
    isbn: str
    titulo: str
    autor: str
    genero: str
    anio: int
    estado: str = "Disponible"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Libro":
        return cls(
            isbn=str(data["isbn"]).strip(),
            titulo=str(data["titulo"]).strip(),
            autor=str(data["autor"]).strip(),
            genero=str(data["genero"]).strip(),
            anio=int(data["anio"]),
            estado=str(data.get("estado", "Disponible")).strip(),
        )


@dataclass
class RegistroPrestamo:
    # Guarda un préstamo y su fecha límite de devolución
    isbn: str
    titulo: str
    fecha_prestamo: str
    fecha_devolucion: Optional[str] = None
    fecha_limite: Optional[str] = None

    @property
    def activo(self) -> bool:
        return self.fecha_devolucion is None

    def vencido(self, ahora: Optional[datetime] = None) -> bool:
        # Indica si un préstamo activo superó su fecha límite
        if not self.activo or not self.fecha_limite:
            return False
        referencia = ahora or datetime.now()
        try:
            limite = datetime.strptime(self.fecha_limite, "%Y-%m-%d %H:%M")
        except ValueError:
            return False
        return referencia > limite

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "RegistroPrestamo":
        devolucion = data.get("fecha_devolucion")
        limite = data.get("fecha_limite")
        return cls(
            isbn=str(data["isbn"]).strip(),
            titulo=str(data["titulo"]).strip(),
            fecha_prestamo=str(data["fecha_prestamo"]).strip(),
            fecha_devolucion=str(devolucion).strip() if devolucion else None,
            fecha_limite=str(limite).strip() if limite else None,
        )


@dataclass
class Usuario:
    # Representa a una persona y controla su acceso y penalizaciones
    documento: str
    nombre: str
    correo: str
    contacto: str
    contrasena_hash: str
    rol: str = "usuario"
    historial: List[RegistroPrestamo] = field(default_factory=list)
    penalizacion_hasta: Optional[str] = None

    def prestamos_activos(self) -> List[RegistroPrestamo]:
        # Retorna los préstamos vigentes del usuario
        return [reg for reg in self.historial if reg.activo]

    def es_administrador(self) -> bool:
        return self.rol.lower() == "administrador"

    def esta_penalizado(self, ahora: Optional[datetime] = None) -> bool:
        # Verifica si el usuario sigue bajo penalización temporal
        if not self.penalizacion_hasta:
            return False
        try:
            fin = datetime.strptime(self.penalizacion_hasta, "%Y-%m-%d %H:%M")
        except ValueError:
            return False
        return (ahora or datetime.now()) < fin

    def verificar_contrasena(self, contrasena: str) -> bool:
        return hashlib.sha256(contrasena.encode("utf-8")).hexdigest() == self.contrasena_hash

    def to_dict(self) -> dict:
        return {
            "documento": self.documento,
            "nombre": self.nombre,
            "correo": self.correo,
            "contacto": self.contacto,
            "contrasena_hash": self.contrasena_hash,
            "rol": self.rol,
            "historial": [reg.to_dict() for reg in self.historial],
            "penalizacion_hasta": self.penalizacion_hasta,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Usuario":
        raw_historial = data.get("historial", [])
        historial = [
            RegistroPrestamo.from_dict(item)
            for item in raw_historial
            if isinstance(item, dict)
        ]
        hash_antiguo = data.get("contrasena_hash")
        if not hash_antiguo:
            hash_antiguo = generar_hash_contrasena(str(data.get("contrasena", "1234")))
        return cls(
            documento=str(data["documento"]).strip(),
            nombre=str(data["nombre"]).strip(),
            correo=str(data["correo"]).strip(),
            contacto=str(data["contacto"]).strip(),
            contrasena_hash=str(hash_antiguo),
            rol=str(data.get("rol", "usuario")).strip().lower(),
            historial=historial,
            penalizacion_hasta=(
                str(data["penalizacion_hasta"]).strip()
                if data.get("penalizacion_hasta") else None
            ),
        )


# --- Gestor principal ---

class GestorBiblioteca:
    # Administra libros, usuarios, préstamos, matriz de movimientos y persistencia
    def __init__(self, archivo_datos: Path = RUTA_DATOS) -> None:
        self.archivo_datos = archivo_datos
        self.libros: List[Libro] = []
        self.usuarios: List[Usuario] = []
        # Matriz de movimientos: cada fila es [fecha, documento, isbn, accion]
        self.matriz_movimientos: List[List[str]] = []
        self.usuario_actual: Optional[Usuario] = None
        self.cargar_datos()

    def registrar_movimiento(self, documento: str, isbn: str, accion: str, fecha: Optional[str] = None) -> None:
        # Agrega una fila a la matriz de movimientos
        fila = [
            fecha or fecha_actual_str(),
            documento.strip(),
            isbn.strip(),
            accion.strip(),
        ]
        self.matriz_movimientos.append(fila)

    def cargar_datos(self) -> None:
        # Carga libros, usuarios y matriz de movimientos desde JSON
        if not self.archivo_datos.exists():
            self.libros = []
            self.usuarios = []
            self.matriz_movimientos = []
            return

        try:
            with self.archivo_datos.open("r", encoding="utf-8") as f:
                contenido = json.load(f)

            if not isinstance(contenido, dict):
                raise ValueError("Estructura JSON inválida.")

            raw_libros = contenido.get("libros", [])
            raw_usuarios = contenido.get("usuarios", [])
            raw_movimientos = contenido.get("movimientos", [])

            if not isinstance(raw_libros, list) or not isinstance(raw_usuarios, list):
                raise ValueError("Las secciones 'libros' y 'usuarios' deben ser listas.")

            self.libros = [Libro.from_dict(item) for item in raw_libros]
            self.usuarios = [Usuario.from_dict(item) for item in raw_usuarios]

            if isinstance(raw_movimientos, list):
                self.matriz_movimientos = [
                    [str(celda) for celda in fila]
                    for fila in raw_movimientos
                    if isinstance(fila, list) and len(fila) == 4
                ]
            else:
                self.matriz_movimientos = []
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            print(
                "Advertencia: El archivo de datos no existía o estaba corrupto. "
                "Se iniciará una biblioteca vacía."
            )
            self.libros = []
            self.usuarios = []
            self.matriz_movimientos = []

    def guardar_datos(self) -> bool:
        # Guarda libros, usuarios y matriz de movimientos en disco
        payload: Dict[str, list] = {
            "libros": [libro.to_dict() for libro in self.libros],
            "usuarios": [usuario.to_dict() for usuario in self.usuarios],
            "movimientos": self.matriz_movimientos,
        }
        try:
            self.archivo_datos.parent.mkdir(parents=True, exist_ok=True)
            with self.archivo_datos.open("w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            return True
        except OSError as exc:
            print(f"Error al guardar los datos: {exc}")
            return False

    # -- Libros --

    def _buscar_isbn_recursivo(
        self, libros_ordenados: List[Libro], objetivo: str, izq: int, der: int
    ) -> Optional[Libro]:
        # [FUNCIÓN RECURSIVA] Búsqueda binaria recursiva sobre libros ordenados por ISBN
        if izq > der:
            return None
        medio = (izq + der) // 2
        actual = libros_ordenados[medio].isbn.lower()
        if actual == objetivo:
            return libros_ordenados[medio]
        if objetivo < actual:
            return self._buscar_isbn_recursivo(libros_ordenados, objetivo, izq, medio - 1)
        return self._buscar_isbn_recursivo(libros_ordenados, objetivo, medio + 1, der)

    def buscar_libro_por_isbn(self, isbn: str) -> Optional[Libro]:
        # Ordena por ISBN y delega la búsqueda a la función recursiva
        isbn_limpio = isbn.strip().lower()
        if not isbn_limpio or not self.libros:
            return None
        ordenados = sorted(self.libros, key=lambda l: l.isbn.lower())
        return self._buscar_isbn_recursivo(ordenados, isbn_limpio, 0, len(ordenados) - 1)

    def agregar_libro(
        self, isbn: str, titulo: str, autor: str, genero: str, anio: int
    ) -> bool:
        # Solo el administrador puede modificar el catálogo
        if not self._administrador_autenticado():
            return False
        if not isbn.strip() or not titulo.strip() or not autor.strip() or not genero.strip():
            return False
        if anio < 1000 or anio > ANIO_MAXIMO_ENTREGA:
            return False
        if self.buscar_libro_por_isbn(isbn) is not None:
            return False
        libro = Libro(
            isbn=isbn.strip(),
            titulo=titulo.strip(),
            autor=autor.strip(),
            genero=genero.strip(),
            anio=anio,
            estado="Disponible",
        )
        self.libros.append(libro)
        self.guardar_datos()
        return True

    def buscar_libros(self, criterio: str, termino: str) -> List[Libro]:
        # Filtra libros según el criterio indicado (isbn, titulo, autor, genero o estado)
        termino_limpio = termino.strip().lower()
        if not termino_limpio:
            return []

        resultados: List[Libro] = []
        for libro in self.libros:
            if criterio == "isbn" and termino_limpio == libro.isbn.lower():
                resultados.append(libro)
            elif criterio == "titulo" and termino_limpio in libro.titulo.lower():
                resultados.append(libro)
            elif criterio == "autor" and termino_limpio in libro.autor.lower():
                resultados.append(libro)
            elif criterio == "genero" and termino_limpio in libro.genero.lower():
                resultados.append(libro)
            elif criterio == "estado" and termino_limpio == libro.estado.lower():
                resultados.append(libro)
        return resultados

    def buscar_por_palabra_clave(self, palabra: str) -> List[Libro]:
        # Busca coincidencias en todos los campos textuales del libro
        clave = palabra.strip().lower()
        if not clave:
            return []
        return [
            libro for libro in self.libros
            if clave in libro.isbn.lower()
            or clave in libro.titulo.lower()
            or clave in libro.autor.lower()
            or clave in libro.genero.lower()
            or clave in libro.estado.lower()
        ]

    def filtrar_por_rango_anios(self, anio_min: int, anio_max: int) -> List[Libro]:
        # Devuelve libros publicados entre anio_min y anio_max (inclusive)
        if anio_min > anio_max:
            anio_min, anio_max = anio_max, anio_min
        return [libro for libro in self.libros if anio_min <= libro.anio <= anio_max]

    def ordenar_catalogo(self, campo: str = "titulo", descendente: bool = False) -> List[Libro]:
        # Retorna una copia ordenada por título, autor, año o estado
        claves = {
            "titulo": lambda l: l.titulo.lower(),
            "autor": lambda l: l.autor.lower(),
            "anio": lambda l: l.anio,
            "estado": lambda l: l.estado.lower(),
        }
        llave = claves.get(campo.lower(), claves["titulo"])
        return sorted(self.libros, key=llave, reverse=descendente)

    def obtener_resumen(self) -> Dict[str, int]:
        # Calcula totales generales de libros, usuarios y préstamos activos
        total_libros = len(self.libros)
        disponibles = sum(1 for l in self.libros if l.estado.lower() == "disponible")
        prestados = sum(1 for l in self.libros if l.estado.lower() == "prestado")
        prestamos_activos = sum(len(u.prestamos_activos()) for u in self.usuarios)
        return {
            "total_libros": total_libros,
            "disponibles": disponibles,
            "prestados": prestados,
            "total_usuarios": len(self.usuarios),
            "prestamos_activos": prestamos_activos,
        }

    def actualizar_libro(
        self,
        isbn: str,
        titulo: Optional[str] = None,
        autor: Optional[str] = None,
        genero: Optional[str] = None,
        anio: Optional[int] = None,
    ) -> bool:
        # Solo el administrador puede actualizar el catálogo
        if not self._administrador_autenticado():
            return False
        if anio is not None and (anio < 1000 or anio > ANIO_MAXIMO_ENTREGA):
            return False
        libro = self.buscar_libro_por_isbn(isbn)
        if libro is None:
            return False
        if titulo is not None:
            libro.titulo = titulo.strip()
        if autor is not None:
            libro.autor = autor.strip()
        if genero is not None:
            libro.genero = genero.strip()
        if anio is not None:
            libro.anio = anio
        self.guardar_datos()
        return True

    def eliminar_libro(self, isbn: str) -> bool:
        # Solo el administrador puede eliminar; no elimina libros prestados
        if not self._administrador_autenticado():
            return False
        libro = self.buscar_libro_por_isbn(isbn)
        if libro is None:
            return False
        if libro.estado.lower() == "prestado":
            return False
        self.libros.remove(libro)
        self.guardar_datos()
        return True

    # -- Usuarios --

    def buscar_usuario_por_documento(self, documento: str) -> Optional[Usuario]:
        # Busca un usuario por su documento de identidad
        doc_limpio = documento.strip().lower()
        for usuario in self.usuarios:
            if usuario.documento.lower() == doc_limpio:
                return usuario
        return None

    def registrar_usuario(
        self,
        documento: str,
        nombre: str,
        correo: str,
        contacto: str,
        contrasena: str,
        rol: str = "usuario",
    ) -> bool:
        # Registra usuarios; solo permite crear un único administrador
        documento = documento.strip()
        nombre = nombre.strip()
        correo = correo.strip()
        contacto = contacto.strip()
        rol = rol.strip().lower()
        if not documento or not nombre or not contacto or len(contrasena) < 4:
            return False
        if not validar_correo(correo):
            return False
        if not contacto.isdigit():
            return False
        if self.buscar_usuario_por_documento(documento) is not None:
            return False
        if rol not in ("usuario", "administrador"):
            return False
        if rol == "administrador" and any(u.es_administrador() for u in self.usuarios):
            return False
        usuario = Usuario(
            documento=documento,
            nombre=nombre,
            correo=correo,
            contacto=contacto,
            contrasena_hash=generar_hash_contrasena(contrasena),
            rol=rol,
            historial=[],
        )
        self.usuarios.append(usuario)
        self.guardar_datos()
        return True

    def iniciar_sesion(self, documento: str, contrasena: str) -> tuple[bool, str]:
        # Valida credenciales, activa la sesión y revisa penalizaciones vencidas
        usuario = self.buscar_usuario_por_documento(documento)
        if usuario is None:
            return False, "No existe un usuario con ese documento."
        if not usuario.verificar_contrasena(contrasena):
            return False, "Contraseña incorrecta."
        self.usuario_actual = usuario
        self.actualizar_penalizaciones()
        return True, usuario.nombre

    def cerrar_sesion(self) -> None:
        # Cierra la sesión activa
        self.usuario_actual = None

    def _administrador_autenticado(self) -> bool:
        # Verifica si el usuario actual tiene rol de administrador
        return self.usuario_actual is not None and self.usuario_actual.es_administrador()

    def actualizar_penalizaciones(self) -> None:
        # Aplica penalización de 7 días si existen préstamos activos vencidos
        ahora = datetime.now()
        cambios = False
        for usuario in self.usuarios:
            if usuario.esta_penalizado(ahora):
                continue
            vencidos = [reg for reg in usuario.prestamos_activos() if reg.vencido(ahora)]
            if vencidos:
                usuario.penalizacion_hasta = (ahora + timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
                cambios = True
        if cambios:
            self.guardar_datos()

    # -- Préstamos y devoluciones --

    def prestar_libro(self, documento: str, isbn: str) -> tuple[bool, str]:
        # Registra un préstamo con plazo de 14 días y lo anota en la matriz
        if self.usuario_actual is None:
            return False, "Debes iniciar sesión."
        if self.usuario_actual.es_administrador():
            return False, "El administrador no solicita préstamos."
        if self.usuario_actual.documento.lower() != documento.strip().lower():
            return False, "Solo puedes solicitar préstamos para tu propia cuenta."

        usuario = self.usuario_actual
        self.actualizar_penalizaciones()
        if usuario.esta_penalizado():
            return False, f"Tu cuenta está penalizada hasta {usuario.penalizacion_hasta}."

        libro = self.buscar_libro_por_isbn(isbn)
        if libro is None:
            return False, "No existe un libro registrado con ese ISBN."
        if libro.estado.lower() != "disponible":
            return False, f"El libro '{libro.titulo}' no está disponible (estado: {libro.estado})."

        ahora = datetime.now()
        fecha_str = ahora.strftime("%Y-%m-%d %H:%M")
        libro.estado = "Prestado"
        registro = RegistroPrestamo(
            isbn=libro.isbn,
            titulo=libro.titulo,
            fecha_prestamo=fecha_str,
            fecha_devolucion=None,
            fecha_limite=(ahora + timedelta(days=14)).strftime("%Y-%m-%d %H:%M"),
        )
        usuario.historial.append(registro)
        self.registrar_movimiento(usuario.documento, libro.isbn, "PRESTAMO", fecha_str)
        self.guardar_datos()
        return True, f"Préstamo registrado: '{libro.titulo}'. Fecha límite: {registro.fecha_limite}."

    def devolver_libro(self, documento: str, isbn: str) -> tuple[bool, str]:
        # Cierra el préstamo activo, aplica penalización si hubo retraso y actualiza la matriz
        if self.usuario_actual is None:
            return False, "Debes iniciar sesión."
        if not self.usuario_actual.es_administrador() and self.usuario_actual.documento.lower() != documento.strip().lower():
            return False, "Solo puedes devolver préstamos de tu propia cuenta."

        usuario = self.buscar_usuario_por_documento(documento)
        if usuario is None:
            return False, "No existe un usuario registrado con ese documento."

        libro = self.buscar_libro_por_isbn(isbn)
        if libro is None:
            return False, "No existe un libro registrado con ese ISBN."
        if libro.estado.lower() != "prestado":
            return False, f"El libro '{libro.titulo}' no figura como prestado."

        isbn_limpio = libro.isbn.lower()
        prestamo_activo: Optional[RegistroPrestamo] = None
        for reg in reversed(usuario.historial):
            if reg.isbn.lower() == isbn_limpio and reg.activo:
                prestamo_activo = reg
                break

        if prestamo_activo is None:
            return False, "Este usuario no tiene un préstamo activo registrado para ese ISBN."

        ahora = datetime.now()
        fecha_str = ahora.strftime("%Y-%m-%d %H:%M")
        if prestamo_activo.vencido(ahora):
            usuario.penalizacion_hasta = (ahora + timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
        prestamo_activo.fecha_devolucion = fecha_str
        libro.estado = "Disponible"
        self.registrar_movimiento(usuario.documento, libro.isbn, "DEVOLUCION", fecha_str)
        self.guardar_datos()
        return True, f"Devolución registrada: '{libro.titulo}' ahora está Disponible."


# --- Entrada y salida por consola ---

def leer_texto_no_vacio(mensaje: str) -> str:
    # Solicita texto obligatorio hasta recibir un valor no vacío
    while True:
        valor = input(mensaje).strip()
        if valor:
            return valor
        print("Error: Este campo no puede quedar vacío.")


def leer_texto_opcional(mensaje: str) -> Optional[str]:
    # Lee un texto opcional; devuelve None si se deja en blanco
    valor = input(mensaje).strip()
    return valor if valor else None


def leer_entero(mensaje: str, minimo: int = 0, maximo: int = 2100) -> int:
    # Solicita un número entero dentro del rango permitido
    while True:
        entrada = input(mensaje).strip()
        try:
            numero = int(entrada)
            if numero < minimo or numero > maximo:
                print(f"Error: Ingresa un número entre {minimo} y {maximo}.")
                continue
            return numero
        except ValueError:
            print("Error: Debes ingresar un número entero válido.")


def leer_entero_opcional(mensaje: str, minimo: int = 1000, maximo: int = ANIO_MAXIMO_ENTREGA) -> Optional[int]:
    # Lee un entero opcional dentro de un rango; devuelve None si se deja vacío
    while True:
        entrada = input(mensaje).strip()
        if not entrada:
            return None
        try:
            numero = int(entrada)
            if numero < minimo or numero > maximo:
                print(f"Error: Ingresa un número entre {minimo} y {maximo}, o deja vacío.")
                continue
            return numero
        except ValueError:
            print("Error: Debes ingresar un número entero válido o deja vacío para mantener el valor actual.")


def mostrar_libros(libros: List[Libro]) -> None:
    # Imprime una tabla con los libros recibidos
    if not libros:
        print("\nNo se encontraron libros.")
        return

    print("\n" + "-" * 92)
    print(f"{'ISBN':<14} | {'Título':<24} | {'Autor':<17} | {'Género':<12} | {'Año':<4} | {'Estado':<10}")
    print("-" * 92)
    for libro in libros:
        titulo = (libro.titulo[:21] + "...") if len(libro.titulo) > 24 else libro.titulo
        autor = (libro.autor[:14] + "...") if len(libro.autor) > 17 else libro.autor
        genero = (libro.genero[:9] + "...") if len(libro.genero) > 12 else libro.genero
        print(
            f"{libro.isbn:<14} | {titulo:<24} | {autor:<17} | "
            f"{genero:<12} | {libro.anio:<4} | {libro.estado:<10}"
        )
    print("-" * 92)


def mostrar_historial_usuario(usuario: Usuario) -> None:
    # Muestra los datos del usuario y su historial de préstamos
    print(f"\nUsuario: {usuario.nombre} (Doc: {usuario.documento})")
    print(f"Correo: {usuario.correo} | Contacto: {usuario.contacto}")
    if not usuario.historial:
        print("Historial vacío: este usuario aún no tiene préstamos registrados.")
        return

    print("-" * 86)
    print(f"{'ISBN':<14} | {'Título':<24} | {'Préstamo':<16} | {'Devolución':<16} | {'Estado':<8}")
    print("-" * 86)
    for reg in usuario.historial:
        titulo = (reg.titulo[:21] + "...") if len(reg.titulo) > 24 else reg.titulo
        dev = reg.fecha_devolucion if reg.fecha_devolucion else "Pendiente"
        estado = "Activo" if reg.activo else "Devuelto"
        print(f"{reg.isbn:<14} | {titulo:<24} | {reg.fecha_prestamo:<16} | {dev:<16} | {estado:<8}")
    print("-" * 86)


def mostrar_matriz_movimientos(matriz: List[List[str]]) -> None:
    # Imprime las filas de la matriz de movimientos en formato de tabla
    if not matriz:
        print("\nNo hay movimientos registrados en la matriz.")
        return

    print("\n" + "-" * 72)
    print(f"{'Fecha':<16} | {'Documento':<14} | {'ISBN':<16} | {'Acción':<14}")
    print("-" * 72)
    for fila in matriz:
        fecha, doc, isbn, accion = fila
        print(f"{fecha:<16} | {doc:<14} | {isbn:<16} | {accion:<14}")
    print("-" * 72)


def mostrar_resumen(gestor: GestorBiblioteca) -> None:
    # Muestra en consola el resumen numérico de la biblioteca
    datos = gestor.obtener_resumen()
    print("\n=== RESUMEN DE LA BIBLIOTECA ===")
    print(f"Total de libros:     {datos['total_libros']}")
    print(f"Libros disponibles:  {datos['disponibles']}")
    print(f"Libros prestados:     {datos['prestados']}")
    print(f"Usuarios registrados:{datos['total_usuarios']}")
    print(f"Préstamos activos:   {datos['prestamos_activos']}")


# --- Menú interactivo ---

def menu_principal() -> None:
    # Gestiona el flujo de sesión y los menús de administrador y usuario
    gestor = GestorBiblioteca()

    if not any(usuario.es_administrador() for usuario in gestor.usuarios):
        print("\n=== CONFIGURACIÓN INICIAL ===")
        print("Crea la única cuenta administradora.")
        documento = leer_texto_no_vacio("Documento del administrador: ")
        nombre = leer_texto_no_vacio("Nombre del administrador: ")
        correo = leer_texto_no_vacio("Correo del administrador: ")
        contacto = leer_texto_no_vacio("Número de contacto: ")
        contrasena = leer_texto_no_vacio("Contraseña (mínimo 4 caracteres): ")
        if not gestor.registrar_usuario(
            documento, nombre, correo, contacto, contrasena, rol="administrador"
        ):
            print("No fue posible crear el administrador. Verifica los datos e inicia nuevamente.")
            return
        print("Administrador creado correctamente.")

    while True:
        # Menú de acceso cuando no hay sesión iniciada
        if gestor.usuario_actual is None:
            print("\n=== BIBLIOTECA PLUS ===")
            print("1. Iniciar sesión")
            print("2. Registrar usuario")
            print("3. Salir")
            opcion = input("Selecciona una opción (1-3): ").strip()

            if opcion == "1":
                documento = leer_texto_no_vacio("Documento: ")
                contrasena = leer_texto_no_vacio("Contraseña: ")
                ok, mensaje = gestor.iniciar_sesion(documento, contrasena)
                print(("Bienvenido/a, " if ok else "Error: ") + mensaje)

            elif opcion == "2":
                documento = leer_texto_no_vacio("Documento: ")
                nombre = leer_texto_no_vacio("Nombre completo: ")
                correo = leer_texto_no_vacio("Correo electrónico: ")
                contacto = leer_texto_no_vacio("Número de contacto: ")
                contrasena = leer_texto_no_vacio("Contraseña (mínimo 4 caracteres): ")
                if gestor.registrar_usuario(documento, nombre, correo, contacto, contrasena):
                    print("Usuario registrado correctamente. Ya puedes iniciar sesión.")
                else:
                    print("Error: datos inválidos, documento repetido o contraseña demasiado corta.")

            elif opcion == "3":
                gestor.guardar_datos()
                print("Datos guardados. ¡Hasta pronto!")
                break
            else:
                print("Opción inválida.")
            continue

        usuario = gestor.usuario_actual
        if usuario.es_administrador():
            # Menú exclusivo para el administrador
            print("\n=== MENÚ ADMINISTRADOR ===")
            print("1. Agregar libro")
            print("2. Buscar libros")
            print("3. Listar catálogo")
            print("4. Actualizar libro")
            print("5. Eliminar libro")
            print("6. Registrar devolución")
            print("7. Consultar usuario")
            print("8. Buscar por palabra clave")
            print("9. Filtrar por años")
            print("10. Ordenar catálogo")
            print("11. Resumen")
            print("12. Ver matriz de movimientos")
            print("13. Cerrar sesión")
            opcion = input("Selecciona una opción (1-13): ").strip()

            if opcion == "1":
                isbn = leer_texto_no_vacio("ISBN / Código único: ")
                titulo = leer_texto_no_vacio("Título: ")
                autor = leer_texto_no_vacio("Autor: ")
                genero = leer_texto_no_vacio("Género: ")
                anio = leer_entero("Año de publicación: ", minimo=1000, maximo=ANIO_MAXIMO_ENTREGA)
                print("Libro agregado." if gestor.agregar_libro(isbn, titulo, autor, genero, anio)
                      else "Error: datos inválidos o ISBN repetido.")

            elif opcion in ("2", "8"):
                if opcion == "2":
                    print("Buscar por: isbn / titulo / autor / genero / estado")
                    criterio = leer_texto_no_vacio("Criterio: ").strip().lower()
                    termino = leer_texto_no_vacio("Término: ")
                    mostrar_libros(gestor.buscar_libros(criterio, termino))
                else:
                    mostrar_libros(gestor.buscar_por_palabra_clave(leer_texto_no_vacio("Palabra clave: ")))

            elif opcion == "3":
                mostrar_libros(gestor.libros)

            elif opcion == "4":
                isbn = leer_texto_no_vacio("ISBN del libro: ")
                if gestor.buscar_libro_por_isbn(isbn) is None:
                    print("No se encontró el libro.")
                    continue
                nuevo_titulo = leer_texto_opcional("Nuevo título: ")
                nuevo_autor = leer_texto_opcional("Nuevo autor: ")
                nuevo_genero = leer_texto_opcional("Nuevo género: ")
                nuevo_anio = leer_entero_opcional(f"Nuevo año (1000-{ANIO_MAXIMO_ENTREGA}): ")
                print("Libro actualizado." if gestor.actualizar_libro(
                    isbn, nuevo_titulo, nuevo_autor, nuevo_genero, nuevo_anio
                ) else "No fue posible actualizar el libro.")

            elif opcion == "5":
                isbn = leer_texto_no_vacio("ISBN del libro: ")
                libro = gestor.buscar_libro_por_isbn(isbn)
                if libro is None:
                    print("No se encontró el libro.")
                elif libro.estado.lower() == "prestado":
                    print("No se puede eliminar un libro prestado.")
                elif gestor.eliminar_libro(isbn):
                    print("Libro eliminado.")

            elif opcion == "6":
                documento = leer_texto_no_vacio("Documento del usuario: ")
                isbn = leer_texto_no_vacio("ISBN del libro: ")
                ok, mensaje = gestor.devolver_libro(documento, isbn)
                print(("Éxito: " if ok else "Error: ") + mensaje)

            elif opcion == "7":
                documento = leer_texto_no_vacio("Documento del usuario: ")
                encontrado = gestor.buscar_usuario_por_documento(documento)
                if encontrado is None:
                    print("No se encontró el usuario.")
                else:
                    mostrar_historial_usuario(encontrado)

            elif opcion == "9":
                anio_min = leer_entero("Año inicial: ", 1000, ANIO_MAXIMO_ENTREGA)
                anio_max = leer_entero("Año final: ", 1000, ANIO_MAXIMO_ENTREGA)
                mostrar_libros(gestor.filtrar_por_rango_anios(anio_min, anio_max))

            elif opcion == "10":
                print("Ordenar por: titulo / autor / anio / estado")
                campo = leer_texto_no_vacio("Campo: ").lower()
                descendente = input("¿Descendente? (s/n): ").strip().lower() == "s"
                mostrar_libros(gestor.ordenar_catalogo(campo, descendente))

            elif opcion == "11":
                mostrar_resumen(gestor)

            elif opcion == "12":
                mostrar_matriz_movimientos(gestor.matriz_movimientos)

            elif opcion == "13":
                gestor.cerrar_sesion()
            else:
                print("Opción inválida.")

        else:
            # Menú para usuarios estándar
            print("\n=== MENÚ DE USUARIO ===")
            print("1. Ver catálogo")
            print("2. Buscar libro")
            print("3. Solicitar préstamo")
            print("4. Devolver préstamo")
            print("5. Ver mi estado")
            print("6. Cerrar sesión")
            opcion = input("Selecciona una opción (1-6): ").strip()

            if opcion == "1":
                mostrar_libros(gestor.libros)
            elif opcion == "2":
                palabra = leer_texto_no_vacio("Palabra clave: ")
                mostrar_libros(gestor.buscar_por_palabra_clave(palabra))
            elif opcion == "3":
                ok, mensaje = gestor.prestar_libro(usuario.documento, leer_texto_no_vacio("ISBN: "))
                print(("Éxito: " if ok else "Error: ") + mensaje)
            elif opcion == "4":
                ok, mensaje = gestor.devolver_libro(usuario.documento, leer_texto_no_vacio("ISBN: "))
                print(("Éxito: " if ok else "Error: ") + mensaje)
            elif opcion == "5":
                mostrar_historial_usuario(usuario)
                if usuario.esta_penalizado():
                    print(f"Estado: PENALIZADO hasta {usuario.penalizacion_hasta}")
                else:
                    print("Estado: Sin penalizaciones activas")
            elif opcion == "6":
                gestor.cerrar_sesion()
            else:
                print("Opción inválida.")


# --- Cierre y punto de entrada ---

# Inicia el programa únicamente cuando se ejecuta este archivo directamente
if __name__ == "__main__":
    menu_principal()