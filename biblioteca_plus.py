from dataclasses import dataclass, asdict
from pathlib import Path
import json
from typing import List, Optional


RUTA_DATOS = Path("catalogo_biblioteca.json")


@dataclass
class Libro:
    isbn: str
    titulo: str
    autor: str
    genero: str
    anio: int
    estado: str = "Disponible"  # "Disponible" o "Prestado"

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


class GestorCatalogo:
    def __init__(self, archivo_datos: Path = RUTA_DATOS) -> None:
        self.archivo_datos = archivo_datos
        self.libros: List[Libro] = []
        self.cargar_datos()

    def cargar_datos(self) -> None:
        if not self.archivo_datos.exists():
            self.libros = []
            return
        try:
            with self.archivo_datos.open("r", encoding="utf-8") as f:
                contenido = json.load(f)
            if isinstance(contenido, list):
                self.libros = [Libro.from_dict(item) for item in contenido]
            else:
                self.libros = []
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            print("Advertencia: El archivo de datos estaba corrupto o vacío. Se iniciará un catálogo limpio.")
            self.libros = []

    def guardar_datos(self) -> None:
        with self.archivo_datos.open("w", encoding="utf-8") as f:
            json.dump(
                [libro.to_dict() for libro in self.libros],
                f,
                ensure_ascii=False,
                indent=2,
            )

    def buscar_por_isbn(self, isbn: str) -> Optional[Libro]:
        isbn_limpio = isbn.strip().lower()
        for libro in self.libros:
            if libro.isbn.lower() == isbn_limpio:
                return libro
        return None

    def agregar_libro(self, isbn: str, titulo: str, autor: str, genero: str, anio: int) -> bool:
        if self.buscar_por_isbn(isbn) is not None:
            return False
        nuevo_libro = Libro(
            isbn=isbn.strip(),
            titulo=titulo.strip(),
            autor=autor.strip(),
            genero=genero.strip(),
            anio=anio,
            estado="Disponible",
        )
        self.libros.append(nuevo_libro)
        self.guardar_datos()
        return True

    def buscar_libros(self, criterio: str, termino: str) -> List[Libro]:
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
        return resultados

    def eliminar_libro(self, isbn: str) -> bool:
        libro = self.buscar_por_isbn(isbn)
        if libro is None:
            return False
        self.libros.remove(libro)
        self.guardar_datos()
        return True


def leer_texto_no_vacio(mensaje: str) -> str:
    while True:
        valor = input(mensaje).strip()
        if valor:
            return valor
        print("Error: Este campo no puede quedar vacío.")


def leer_entero(mensaje: str, minimo: int = 0, maximo: int = 2100) -> int:
    while True:
        entrada = input(mensaje).strip()
        try:
            numero = int(entrada)
            if numero < minimo or numero > maximo:
                print(f"Error: Ingresa un número entre {minimo} y {maximo}.")
                continue
            return numero
        except ValueError:
            print("Error: Debes ingresar un número entero válido (no letras ni símbolos).")


def mostrar_libros(libros: List[Libro]) -> None:
    if not libros:
        print("\nNo se encontraron libros para mostrar.")
        return

    print("\n" + "-" * 80)
    print(f"{'ISBN':<15} | {'Título':<25} | {'Autor':<18} | {'Año':<4} | {'Estado':<10}")
    print("-" * 80)
    for libro in libros:
        titulo_corto = (libro.titulo[:22] + "...") if len(libro.titulo) > 25 else libro.titulo
        autor_corto = (libro.autor[:15] + "...") if len(libro.autor) > 18 else libro.autor
        print(
            f"{libro.isbn:<15} | {titulo_corto:<25} | {autor_corto:<18} | "
            f"{libro.anio:<4} | {libro.estado:<10}"
        )
    print("-" * 80)


def menu_principal() -> None:
    gestor = GestorCatalogo()

    while True:
        print("\n=== BIBLIOTECA PLUS (FASE 1 - PYTHON) ===")
        print("1. Agregar libro")
        print("2. Buscar libro (ISBN / Título / Autor)")
        print("3. Listar catálogo completo")
        print("4. Eliminar libro por ISBN")
        print("5. Guardar y salir")

        opcion = input("Selecciona una opción (1-5): ").strip()

        if opcion == "1":
            isbn = leer_texto_no_vacio("ISBN / Código único: ")
            titulo = leer_texto_no_vacio("Título: ")
            autor = leer_texto_no_vacio("Autor: ")
            genero = leer_texto_no_vacio("Género: ")
            anio = leer_entero("Año de publicación: ", minimo=1000, maximo=2026)

            if gestor.agregar_libro(isbn, titulo, autor, genero, anio):
                print("Libro agregado y guardado correctamente.")
            else:
                print("Error: Ya existe un libro registrado con ese ISBN.")

        elif opcion == "2":
            print("\nBuscar por:")
            print("a) ISBN exacto")
            print("b) Título (coincidencia parcial)")
            print("c) Autor (coincidencia parcial)")
            sub = input("Elige (a/b/c): ").strip().lower()

            mapa_criterios = {"a": "isbn", "b": "titulo", "c": "autor"}
            if sub not in mapa_criterios:
                print("Opción de búsqueda no válida.")
                continue

            termino = leer_texto_no_vacio("Ingresa el término de búsqueda: ")
            encontrados = gestor.buscar_libros(mapa_criterios[sub], termino)
            mostrar_libros(encontrados)

        elif opcion == "3":
            mostrar_libros(gestor.libros)

        elif opcion == "4":
            isbn = leer_texto_no_vacio("Ingresa el ISBN del libro a eliminar: ")
            if gestor.eliminar_libro(isbn):
                print("Libro eliminado del catálogo.")
            else:
                print("No se encontró ningún libro con ese ISBN.")

        elif opcion == "5":
            gestor.guardar_datos()
            print("Cambios guardados. ¡Hasta pronto!")
            break

        else:
            print("Opción inválida. Por favor elige un número del 1 al 5.")


if __name__ == "__main__":
    menu_principal()