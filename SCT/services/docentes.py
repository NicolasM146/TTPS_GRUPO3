"""Operaciones docentes: asignaciones (RF22), consulta (RF15) y listado esperado (RF16).

No muta SCT ni cupos: esa responsabilidad es del módulo de cambios.
"""
import csv
import io

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q

from SCT.models import (
    AsignacionDocente, CambioTransitorio, Comision, Inscripcion,
    MembresiaDocente, PerfilUsuario, Turno, TurnoComision, Unidad,
)
from SCT.services.academico import alcance, perfil
from SCT.services.usuarios import bloquear_catedras, exigir_admin, registrar


def exigir_personal(actor):
    if perfil(actor).rol not in (PerfilUsuario.Rol.DOCENTE, PerfilUsuario.Rol.ADMIN):
        raise PermissionDenied


# ---------------------------------------------------------------- RF22
@transaction.atomic
def asignar_docente(actor, docente_id, comision_id, unidad_id, modalidad, turno_id=None):
    """Asocia un docente a una comisión y unidad. Solo administrador."""
    exigir_admin(actor)
    bloquear_catedras()
    try:
        docente = PerfilUsuario.objects.select_related("usuario").get(
            pk=docente_id, rol=PerfilUsuario.Rol.DOCENTE, desactivado_en__isnull=True,
        )
        comision = Comision.objects.select_related("cursada__catedra").get(pk=comision_id)
        unidad = Unidad.objects.get(pk=unidad_id)
    except (PerfilUsuario.DoesNotExist, Comision.DoesNotExist, Unidad.DoesNotExist):
        raise ValidationError("Docente, comisión o unidad inexistente.")
    turno = None
    if turno_id:
        try:
            turno = Turno.objects.get(pk=turno_id)
        except Turno.DoesNotExist:
            raise ValidationError("El turno no existe.")
    if modalidad not in AsignacionDocente.Modalidad.values:
        raise ValidationError("Modalidad inválida.")
    if modalidad == AsignacionDocente.Modalidad.ROTATIVA and turno is None:
        raise ValidationError("Una asignación rotativa requiere indicar el turno.")
    if modalidad == AsignacionDocente.Modalidad.FIJA and turno is not None:
        raise ValidationError("Una asignación fija abarca toda la unidad: no lleva turno.")
    catedra = comision.cursada.catedra
    if not MembresiaDocente.objects.filter(docente=docente, catedra=catedra).exists():
        raise ValidationError("El docente no pertenece a la cátedra de la comisión.")
    if AsignacionDocente.objects.filter(
        docente=docente, comision=comision, unidad=unidad, turno=turno,
    ).exists():
        raise ValidationError("Esa asignación ya existe.")
    asignacion = AsignacionDocente(
        docente=docente, comision=comision, unidad=unidad, turno=turno, modalidad=modalidad,
    )
    asignacion.full_clean()
    asignacion.save()
    registrar(actor, asignacion, "RF22", None, {
        "docente": docente.pk, "comision": comision.pk, "unidad": unidad.pk,
        "turno": turno.pk if turno else None, "modalidad": modalidad,
    }, catedra=catedra)
    return asignacion


# ---------------------------------------------------------------- RF15
def turnos_del_docente(actor):
    """Turnos sobre los que el usuario puede consultar y exportar.

    Administrador: toda su cobertura. Docente: solo lo asignado (RF15 dice "asignados").
    """
    exigir_personal(actor)
    p = perfil(actor)
    if p.rol == PerfilUsuario.Rol.ADMIN:
        return alcance(actor, Turno)
    filtro = Q(pk__in=[])
    for a in AsignacionDocente.objects.filter(docente=p):
        if a.turno_id:
            filtro |= Q(pk=a.turno_id)
        else:
            filtro |= Q(
                actividad__unidad=a.unidad_id, turnocomision__comision=a.comision_id,
                turnocomision__tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
            )
    return Turno.objects.filter(filtro).distinct()


def turno_autorizado(actor, turno_id):
    """Devuelve el turno o levanta Turno.DoesNotExist (la vista responde 404, sin IDOR)."""
    return turnos_del_docente(actor).select_related(
        "actividad__tipo", "actividad__unidad__cursada__catedra",
    ).get(pk=turno_id)


def esperados(turno):
    """Misma lógica que cupos(): regulares - salidas + entradas, sin duplicar alumnos."""
    regulares = {
        i.pk: i for i in Inscripcion.objects.filter(
            comision__turnocomision__turno=turno,
            comision__turnocomision__tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
            fecha_baja__isnull=True,
        ).select_related("alumno__usuario")
    }
    cambios = CambioTransitorio.objects.filter(
        Q(estado__in=["activo", "efectivo"]) | Q(reubicacion_pendiente=True),
    )
    salen = set(cambios.filter(turno_origen=turno).values_list("inscripcion_id", flat=True))
    entran = {
        c.inscripcion_id: c.inscripcion for c in cambios.filter(
            turno_destino=turno, reubicacion_pendiente=False,
        ).select_related("inscripcion__alumno__usuario")
    }
    propios = [i for pk, i in regulares.items() if pk not in salen]
    externos = [i for pk, i in entran.items() if pk not in regulares]
    clave = lambda i: (i.alumno.usuario.last_name.lower(), i.alumno.usuario.first_name.lower())
    return sorted(propios, key=clave), sorted(externos, key=clave)


def detalle_turno(actor, turno_id):
    turno = turno_autorizado(actor, turno_id)
    propios, externos = esperados(turno)
    return {"turno": turno, "regulares": len(propios), "externos": len(externos),
            "total": len(propios) + len(externos)}


# ---------------------------------------------------------------- RF16
def _celda(valor):
    """Neutraliza inyección de fórmulas en planillas."""
    valor = str(valor)
    return "'" + valor if valor[:1] in ("=", "+", "-", "@", "\t", "\r") else valor


def exportar_csv(actor, turno_id):
    turno = turno_autorizado(actor, turno_id)
    propios, externos = esperados(turno)
    salida = io.StringIO(newline="")
    # Excel en configuración regional es-AR separa columnas con ";" y no con ",".
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(["Nombre", "Apellido", "Legajo", "Condición"])
    for condicion, filas in (("Regular", propios), ("Externo", externos)):
        for i in filas:
            u = i.alumno.usuario
            escritor.writerow([_celda(u.first_name), _celda(u.last_name),
                               _celda(i.alumno.legajo or ""), condicion])
    return salida.getvalue()