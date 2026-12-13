from dataclasses import dataclass, asdict, field
from datetime import datetime
from pathlib import Path
import json
from typing import Dict, List, Optional

RUTA_DATOS = Path("biblioteca_datos.json")


def fecha_actual_str() -> str:
    # Devuelve la fecha y hora actuales formateadas para registros
    return datetime.now().strftime("%Y-%m-%d %H:%M")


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
    # Guarda un préstamo y su fecha de devolución (None si sigue activo)
    isbn: str
    titulo: str
    fecha_prestamo: str
    fecha_devolucion: Optional[str] = None

    @property
    def activo(self) -> bool:
        return self.fecha_devolucion is None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "RegistroPrestamo":
        devolucion = data.get("fecha_devolucion")
        return cls(
            isbn=str(data["isbn"]).strip(),
            titulo=str(data["titulo"]).strip(),
            fecha_prestamo=str(data["fecha_prestamo"]).strip(),
            fecha_devolucion=str(devolucion).strip() if devolucion else None,
        )


@dataclass
class Usuario:
    # Representa un usuario y el historial de sus préstamos
    documento: str
    nombre: str
    correo: str
    contacto: str
    historial: List[RegistroPrestamo] = field(default_factory=list)

    def prestamos_activos(self) -> List[RegistroPrestamo]:
        # Retorna solo los préstamos aún no devueltos
        return [reg for reg in self.historial if reg.activo]

    def to_dict(self) -> dict:
        return {
            "documento": self.documento,
            "nombre": self.nombre,
            "correo": self.correo,
            "contacto": self.contacto,
            "historial": [reg.to_dict() for reg in self.historial],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Usuario":
        raw_historial = data.get("historial", [])
        historial = [
            RegistroPrestamo.from_dict(item)
            for item in raw_historial
            if isinstance(item, dict)
        ]
        return cls(
            documento=str(data["documento"]).strip(),
            nombre=str(data["nombre"]).strip(),
            correo=str(data["correo"]).strip(),
            contacto=str(data["contacto"]).strip(),
            historial=historial,
        )


# --- Gestor principal ---

class GestorBiblioteca:
    # Administra libros, usuarios, préstamos y persistencia en JSON
    def __init__(self, archivo_datos: Path = RUTA_DATOS) -> None:
        self.archivo_datos = archivo_datos
        self.libros: List[Libro] = []
        self.usuarios: List[Usuario] = []
        self.cargar_datos()

    def cargar_datos(self) -> None:
        # Carga libros y usuarios desde JSON; inicia vacío si no existe o falla
        if not self.archivo_datos.exists():
            self.libros = []
            self.usuarios = []
            return

        try:
            with self.archivo_datos.open("r", encoding="utf-8") as f:
                contenido = json.load(f)

            if not isinstance(contenido, dict):
                raise ValueError("Estructura JSON inválida.")

            raw_libros = contenido.get("libros", [])
            raw_usuarios = contenido.get("usuarios", [])

            if not isinstance(raw_libros, list) or not isinstance(raw_usuarios, list):
                raise ValueError("Las secciones 'libros' y 'usuarios' deben ser listas.")

            self.libros = [Libro.from_dict(item) for item in raw_libros]
            self.usuarios = [Usuario.from_dict(item) for item in raw_usuarios]
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            print(
                "Advertencia: El archivo de datos no existía o estaba corrupto. "
                "Se iniciará una biblioteca vacía."
            )
            self.libros = []
            self.usuarios = []

    def guardar_datos(self) -> None:
        # Guarda el estado actual de libros y usuarios en disco
        payload: Dict[str, list] = {
            "libros": [libro.to_dict() for libro in self.libros],
            "usuarios": [usuario.to_dict() for usuario in self.usuarios],
        }
        with self.archivo_datos.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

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
        # Registra un libro nuevo si el ISBN no está repetido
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
        # Actualiza únicamente los campos enviados y guarda los cambios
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
        # Elimina un libro solo si existe y no está prestado
        libro = self.buscar_libro_por_isbn(isbn)
        if libro is None:
            return False
        if libro.estado == "Prestado":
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
        self, documento: str, nombre: str, correo: str, contacto: str
    ) -> bool:
        # Registra un usuario nuevo si no existe otro con el mismo documento
        if self.buscar_usuario_por_documento(documento) is not None:
            return False
        usuario = Usuario(
            documento=documento.strip(),
            nombre=nombre.strip(),
            correo=correo.strip(),
            contacto=contacto.strip(),
            historial=[],
        )
        self.usuarios.append(usuario)
        self.guardar_datos()
        return True

    # -- Préstamos y devoluciones --

    def prestar_libro(self, documento: str, isbn: str) -> tuple[bool, str]:
        # Asigna un libro disponible a un usuario y registra el préstamo
        usuario = self.buscar_usuario_por_documento(documento)
        if usuario is None:
            return False, "No existe un usuario registrado con ese documento."

        libro = self.buscar_libro_por_isbn(isbn)
        if libro is None:
            return False, "No existe un libro registrado con ese ISBN."

        if libro.estado != "Disponible":
            return False, f"El libro '{libro.titulo}' no está disponible (estado: {libro.estado})."

        libro.estado = "Prestado"
        registro = RegistroPrestamo(
            isbn=libro.isbn,
            titulo=libro.titulo,
            fecha_prestamo=fecha_actual_str(),
            fecha_devolucion=None,
        )
        usuario.historial.append(registro)
        self.guardar_datos()
        return True, f"Préstamo registrado: '{libro.titulo}' asignado a {usuario.nombre}."

    def devolver_libro(self, documento: str, isbn: str) -> tuple[bool, str]:
        # Cierra el préstamo activo del usuario y marca el libro como disponible
        usuario = self.buscar_usuario_por_documento(documento)
        if usuario is None:
            return False, "No existe un usuario registrado con ese documento."

        libro = self.buscar_libro_por_isbn(isbn)
        if libro is None:
            return False, "No existe un libro registrado con ese ISBN."

        isbn_limpio = libro.isbn.lower()
        prestamo_activo: Optional[RegistroPrestamo] = None
        for reg in reversed(usuario.historial):
            if reg.isbn.lower() == isbn_limpio and reg.activo:
                prestamo_activo = reg
                break

        if prestamo_activo is None:
            return False, "Este usuario no tiene un préstamo activo registrado para ese ISBN."

        prestamo_activo.fecha_devolucion = fecha_actual_str()
        libro.estado = "Disponible"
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


def leer_entero_opcional(mensaje: str, minimo: int = 1000, maximo: int = 2026) -> Optional[int]:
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
    # Ejecuta el bucle principal del menú de consola
    gestor = GestorBiblioteca()

    while True:
        print("\n=== BIBLIOTECA PLUS ===")
        print("1. Agregar libro")
        print("2. Buscar / filtrar libros")
        print("3. Listar catálogo completo")
        print("4. Actualizar libro por ISBN")
        print("5. Eliminar libro por ISBN")
        print("6. Registrar usuario")
        print("7. Consultar historial de usuario")
        print("8. Prestar libro")
        print("9. Devolver libro")
        print("10. Guardar y salir")
        print("11. Buscar por palabra clave")
        print("12. Filtrar por rango de años")
        print("13. Ordenar catálogo")
        print("14. Resumen rápido de la biblioteca")

        opcion = input("Selecciona una opción (1-14): ").strip()

        if opcion == "1":
            isbn = leer_texto_no_vacio("ISBN / Código único: ")
            titulo = leer_texto_no_vacio("Título: ")
            autor = leer_texto_no_vacio("Autor: ")
            genero = leer_texto_no_vacio("Género: ")
            anio = leer_entero("Año de publicación: ", minimo=1000, maximo=2026)

            if gestor.agregar_libro(isbn, titulo, autor, genero, anio):
                print("Libro agregado y guardado.")
            else:
                print("Error: Ya existe un libro con ese ISBN.")

        elif opcion == "2":
            print("\nBuscar / filtrar por:")
            print("a) ISBN exacto")
            print("b) Título (parcial)")
            print("c) Autor (parcial)")
            print("d) Género (parcial)")
            print("e) Estado (Disponible / Prestado)")
            sub = input("Elige (a-e): ").strip().lower()

            mapa = {
                "a": "isbn",
                "b": "titulo",
                "c": "autor",
                "d": "genero",
                "e": "estado",
            }
            if sub not in mapa:
                print("Opción no válida.")
                continue

            termino = leer_texto_no_vacio("Ingresa el valor a buscar: ")
            encontrados = gestor.buscar_libros(mapa[sub], termino)
            mostrar_libros(encontrados)

        elif opcion == "3":
            mostrar_libros(gestor.libros)

        elif opcion == "4":
            isbn = leer_texto_no_vacio("ISBN del libro a actualizar: ")
            if gestor.buscar_libro_por_isbn(isbn) is None:
                print("No se encontró ningún libro con ese ISBN.")
                continue

            print("Deja en blanco los campos que no quieras modificar:")
            nuevo_titulo = leer_texto_opcional("Nuevo título: ")
            nuevo_autor = leer_texto_opcional("Nuevo autor: ")
            nuevo_genero = leer_texto_opcional("Nuevo género: ")
            nuevo_anio = leer_entero_opcional("Nuevo año (1000-2026): ")

            if gestor.actualizar_libro(
                isbn,
                titulo=nuevo_titulo,
                autor=nuevo_autor,
                genero=nuevo_genero,
                anio=nuevo_anio,
            ):
                print("Libro actualizado.")
            else:
                print("No fue posible actualizar el libro.")

        elif opcion == "5":
            isbn = leer_texto_no_vacio("ISBN del libro a eliminar: ")
            libro = gestor.buscar_libro_por_isbn(isbn)
            if libro is None:
                print("No se encontró ningún libro con ese ISBN.")
            elif libro.estado == "Prestado":
                print("No se puede eliminar un libro que actualmente está Prestado.")
            elif gestor.eliminar_libro(isbn):
                print("Libro eliminado del catálogo.")

        elif opcion == "6":
            documento = leer_texto_no_vacio("ID / Documento del usuario: ")
            nombre = leer_texto_no_vacio("Nombre completo: ")
            correo = leer_texto_no_vacio("Correo electrónico: ")
            contacto = leer_texto_no_vacio("Número de contacto: ")

            if gestor.registrar_usuario(documento, nombre, correo, contacto):
                print("Usuario registrado correctamente.")
            else:
                print("Error: Ya existe un usuario con ese documento.")

        elif opcion == "7":
            documento = leer_texto_no_vacio("Documento del usuario: ")
            usuario = gestor.buscar_usuario_por_documento(documento)
            if usuario is None:
                print("No se encontró ningún usuario con ese documento.")
            else:
                mostrar_historial_usuario(usuario)

        elif opcion == "8":
            documento = leer_texto_no_vacio("Documento del usuario: ")
            isbn = leer_texto_no_vacio("ISBN del libro a prestar: ")
            ok, mensaje = gestor.prestar_libro(documento, isbn)
            print(("Éxito: " if ok else "Error: ") + mensaje)

        elif opcion == "9":
            documento = leer_texto_no_vacio("Documento del usuario: ")
            isbn = leer_texto_no_vacio("ISBN del libro a devolver: ")
            ok, mensaje = gestor.devolver_libro(documento, isbn)
            print(("Éxito: " if ok else "Error: ") + mensaje)

        elif opcion == "10":
            gestor.guardar_datos()
            print("Datos guardados. ¡Hasta pronto!")
            break

        elif opcion == "11":
            palabra = leer_texto_no_vacio("Palabra clave: ")
            mostrar_libros(gestor.buscar_por_palabra_clave(palabra))

        elif opcion == "12":
            anio_min = leer_entero("Año inicial: ", minimo=1000, maximo=2026)
            anio_max = leer_entero("Año final: ", minimo=1000, maximo=2026)
            mostrar_libros(gestor.filtrar_por_rango_anios(anio_min, anio_max))

        elif opcion == "13":
            print("Ordenar por: 1) título | 2) autor | 3) año | 4) estado")
            c_op = input("Campo (1-4): ").strip()
            campos = {"1": "titulo", "2": "autor", "3": "anio", "4": "estado"}
            if c_op not in campos:
                print("Campo no válido.")
                continue
            desc = input("¿Orden descendente? (s/n): ").strip().lower() == "s"
            mostrar_libros(gestor.ordenar_catalogo(campos[c_op], descendente=desc))

        elif opcion == "14":
            mostrar_resumen(gestor)

        else:
            print("Opción inválida. Elige un número del 1 al 14.")


# --- Punto de entrada ---

# Ejecuta el programa solo si este archivo es el script principal
if __name__ == "__main__":
    menu_principal()