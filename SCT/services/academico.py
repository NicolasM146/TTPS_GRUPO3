"""Permisos, consultas y escrituras del módulo académico."""
from datetime import datetime, time, timedelta
from itertools import groupby

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.utils import timezone
import json

from SCT.models import (
    Actividad, AsignacionDocente, CambioTransitorio, Catedra, Comision,
    Cursada, EventoAuditoria, Inscripcion, IntentoFallidoSCT, MembresiaDocente,
    PerfilUsuario, TipoActividad, Turno, TurnoComision, Unidad,
)

MODELOS = {
    "catedras": Catedra, "cursadas": Cursada, "comisiones": Comision,
    "unidades": Unidad, "tipos": TipoActividad, "actividades": Actividad,
    "turnos": Turno,
}
CODIGO_CATEDRA_DEMO = "DEMO-FFB"
CODIGO_HISTOLOGIA_DEMO = "DEMO-HISTO"
CODIGOS_CATEDRAS_DEMO = (CODIGO_CATEDRA_DEMO, CODIGO_HISTOLOGIA_DEMO)
COMISIONES_DEMO = {
    "1": ("alumno_demo", "DEMO-10001/1"),
    "2": ("alumno2_demo", "DEMO-10002/1"),
}


def perfil(user):
    if not user.is_authenticated or not user.is_active:
        raise PermissionDenied
    try:
        return user.perfilusuario
    except PerfilUsuario.DoesNotExist:
        raise PermissionDenied("Tu cuenta no tiene un perfil SCT asignado.")


def es_admin(user):
    return perfil(user).rol == PerfilUsuario.Rol.ADMIN


def exigir_gestion(user, recurso):
    p = perfil(user)
    if p.rol not in (PerfilUsuario.Rol.ADMIN, PerfilUsuario.Rol.DOCENTE):
        raise PermissionDenied


def catedras_visibles(user):
    p = perfil(user)
    if p.rol == PerfilUsuario.Rol.ADMIN:
        return Catedra.objects.all()
    if p.rol == PerfilUsuario.Rol.DOCENTE:
        return Catedra.objects.filter(membresiadocente__docente=p).distinct()
    return Catedra.objects.filter(
        cursada__inscripcion__alumno=p,
        cursada__inscripcion__fecha_baja__isnull=True,
        cursada__desactivada_en__isnull=True,
    ).distinct()


FILTROS_CURSADA_ACTIVA = {
    Cursada: {"desactivada_en__isnull": True},
    Comision: {"cursada__desactivada_en__isnull": True},
    Unidad: {"cursada__desactivada_en__isnull": True},
    Actividad: {"unidad__cursada__desactivada_en__isnull": True},
    Turno: {"actividad__unidad__cursada__desactivada_en__isnull": True},
}


def alcance(user, modelo):
    ids = catedras_visibles(user).values("pk")
    rutas = {
        Catedra: "pk", Cursada: "catedra_id", Comision: "cursada__catedra_id",
        Unidad: "cursada__catedra_id", Actividad: "unidad__cursada__catedra_id",
        Turno: "actividad__unidad__cursada__catedra_id",
    }
    if modelo == TipoActividad:
        return modelo.objects.all()
    return modelo.objects.filter(**{rutas[modelo] + "__in": ids})


def alcance_activo(user, modelo):
    """Registros en el alcance del usuario cuya cursada sigue activa."""
    qs = alcance(user, modelo)
    filtro = FILTROS_CURSADA_ACTIVA.get(modelo)
    return qs.filter(**filtro) if filtro else qs


def cursada_de(obj):
    if isinstance(obj, Cursada):
        return obj
    if isinstance(obj, (Comision, Unidad)):
        return obj.cursada
    if isinstance(obj, Actividad):
        return obj.unidad.cursada
    if isinstance(obj, Turno):
        return obj.actividad.unidad.cursada
    return None


def catedra_de(obj):
    if isinstance(obj, Catedra):
        return obj
    if isinstance(obj, Cursada):
        return obj.catedra
    if isinstance(obj, Comision) or isinstance(obj, Unidad):
        return obj.cursada.catedra
    if isinstance(obj, Actividad):
        return obj.unidad.cursada.catedra
    if isinstance(obj, Turno):
        return obj.actividad.unidad.cursada.catedra
    return None


def instantanea(obj):
    datos = {f.name: getattr(obj, f.attname) for f in obj._meta.fields}
    if isinstance(obj, Turno):
        datos["comisiones"] = list(obj.comisiones.values_list("pk", flat=True))
    return json.loads(json.dumps(datos, cls=DjangoJSONEncoder))


def auditar(user, obj, operacion, antes=None, despues=None):
    EventoAuditoria.objects.create(
        catedra=catedra_de(obj), actor=user, rol_actor=perfil(user).rol,
        operacion=operacion, entidad=obj._meta.model_name, entidad_id=obj.pk,
        antes=antes, despues=despues,
    )


CAMPOS_RF02 = ("anticipacion_minutos", "dias_apertura", "limite_sct_por_defecto")
CAMPOS_IDENTIDAD_CATEDRA = ("nombre", "codigo")


def _auditar_catedra(user, catedra, antes):
    """Audita la materia separando RF02 (política de SCT) de su identidad.

    Un mismo formulario edita nombre, código y los parámetros de RF02, pero el
    SRS los describe como operaciones distintas: la política de ventanas y
    cupos es RF02 y el alta/edición de la materia es ``crear_catedra``/
    ``editar_catedra``. Se comparan solo los campos de cada grupo para no
    confundirlos.
    """
    despues = instantanea(catedra)
    if antes is None:
        auditar(user, catedra, "crear_catedra", antes=None, despues=despues)
        return
    if any(antes[campo] != despues[campo] for campo in CAMPOS_RF02):
        auditar(user, catedra, "RF02", antes=antes, despues=despues)
    if any(antes[campo] != despues[campo] for campo in CAMPOS_IDENTIDAD_CATEDRA):
        auditar(user, catedra, "editar_catedra", antes=antes, despues=despues)


def _motivo_contexto_turno_bloqueado(turno, accion):
    cursada = turno.actividad.unidad.cursada
    if cursada.desactivada_en is not None:
        return f"La cursada está desactivada; no se puede {accion} el turno."
    if turno.actividad.estado == "cancelado":
        return f"La actividad está cancelada; no se puede {accion} el turno."
    return None


def motivo_no_editar_turno(turno):
    bloqueo = _motivo_contexto_turno_bloqueado(turno, "modificar")
    if bloqueo:
        return bloqueo
    if turno.estado == "cancelado":
        return "El turno está cancelado; no se puede editar."
    if turno.inicio <= timezone.now():
        return "El turno ya comenzó o finalizó; no se puede editar."
    if CambioTransitorio.objects.filter(
        Q(turno_origen=turno) | Q(turno_destino=turno),
    ).exists():
        return (
            "El turno tiene SCT vinculados. Coordiná la operación con el módulo "
            "de cambios para conservar el historial."
        )
    return None


def motivo_no_eliminar_turno(turno):
    bloqueo = _motivo_contexto_turno_bloqueado(turno, "eliminar")
    if bloqueo:
        return bloqueo
    if turno.inicio <= timezone.now():
        return "El turno ya comenzó o finalizó; no se puede eliminar."
    if CambioTransitorio.objects.filter(
        Q(turno_origen=turno) | Q(turno_destino=turno),
    ).exists():
        return (
            "El turno tiene SCT vinculados. Coordiná la baja con el módulo "
            "de cambios para conservar el historial."
        )
    if not turno.es_recuperacion and Inscripcion.objects.filter(
        comision__turnocomision__turno=turno,
        comision__turnocomision__tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
        fecha_baja__isnull=True,
    ).exists():
        return "El turno tiene estudiantes regulares esperados; no se puede eliminar."
    if AsignacionDocente.objects.filter(turno=turno).exists():
        return "El turno tiene asignaciones docentes rotativas. Reasignalas antes de eliminarlo."
    return None


def turnos_relacionados(obj):
    if isinstance(obj, Turno):
        return Turno.objects.filter(pk=obj.pk)
    if isinstance(obj, Actividad):
        return Turno.objects.filter(actividad=obj)
    if isinstance(obj, Unidad):
        return Turno.objects.filter(actividad__unidad=obj)
    if isinstance(obj, Comision):
        return Turno.objects.filter(comisiones=obj)
    if isinstance(obj, Cursada):
        return Turno.objects.filter(actividad__unidad__cursada=obj)
    return Turno.objects.none()


def _crear_cursada_actual(user, catedra):
    """Crea la cursada del año local para una cátedra nueva, una sola vez."""
    cursada, creada = Cursada.objects.get_or_create(
        catedra=catedra,
        periodo=str(timezone.localdate().year),
    )
    if creada:
        auditar(user, cursada, "alta_academica", antes=None, despues=instantanea(cursada))
    return cursada


@transaction.atomic
def guardar(user, recurso, form):
    exigir_gestion(user, recurso)
    # En motores con bloqueos de fila, serializa ediciones del cronograma.
    list(Catedra.objects.filter(
        pk__in=catedras_visibles(user).values("pk"),
    ).select_for_update().order_by("pk"))
    form.full_clean()
    if form.errors:
        raise ValidationError("Revisá los datos del formulario antes de guardar.")
    obj = form.instance
    nuevo = obj.pk is None
    asignarme = bool(form.cleaned_data.get("asignarme", False))
    docente_asignado = form.cleaned_data.get("docente_asignado")
    admin = es_admin(user)
    anterior = None
    if not nuevo:
        anterior = alcance(user, type(obj)).select_for_update().get(pk=obj.pk)
        padre = {Cursada: "catedra_id", Comision: "cursada_id",
                 Unidad: "cursada_id", Actividad: "unidad_id", Turno: "actividad_id"}.get(type(obj))
        if padre and getattr(anterior, padre) != getattr(obj, padre):
            raise ValidationError("No se puede trasladar un registro existente a otra cátedra, unidad o actividad. Creá un registro nuevo para conservar las relaciones.")
        if isinstance(obj, Turno):
            motivo = motivo_no_editar_turno(anterior)
            if motivo:
                raise ValidationError(motivo)
            if obj.inicio <= timezone.now():
                raise ValidationError("La nueva fecha del turno debe ser futura.")
            comisiones_anteriores = set(
                anterior.comisiones.values_list("pk", flat=True),
            )
            comisiones_nuevas = set(
                form.cleaned_data["comisiones"].values_list("pk", flat=True),
            )
            if (
                comisiones_anteriores != comisiones_nuevas
                and not anterior.es_recuperacion
                and Inscripcion.objects.filter(
                    comision__turnocomision__turno=anterior,
                    comision__turnocomision__tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
                    fecha_baja__isnull=True,
                ).exists()
            ):
                raise ValidationError(
                    "No se pueden cambiar las comisiones de un turno con estudiantes "
                    "regulares esperados.",
                )
            asignaciones_fuera_de_comision = AsignacionDocente.objects.filter(
                turno=anterior,
            ).exclude(comision_id__in=comisiones_nuevas)
            if comisiones_anteriores != comisiones_nuevas and asignaciones_fuera_de_comision.exists():
                raise ValidationError(
                    "No se puede quitar una comisión asignada a un docente rotativo; "
                    "reasigná al docente antes de modificar el turno.",
                )
        cambio = instantanea(anterior) != instantanea(obj)
        if isinstance(obj, Turno):
            cambio = cambio or set(anterior.comisiones.values_list("pk", flat=True)) != set(
                form.cleaned_data["comisiones"].values_list("pk", flat=True)
            )
        if not isinstance(obj, Catedra) and cambio:
            relacionados = list(turnos_relacionados(anterior).values_list("pk", flat=True))
            if CambioTransitorio.objects.filter(
                Q(turno_origen_id__in=relacionados) | Q(turno_destino_id__in=relacionados),
            ).exists():
                raise ValidationError("Este registro tiene SCT vinculados. Su modificación debe coordinarse con el módulo de cambios para conservar el historial.")
    catedra = catedra_de(obj)
    if not es_admin(user) and (
        (nuevo and isinstance(obj, Catedra))
        or (catedra and not catedras_visibles(user).filter(pk=catedra.pk).exists())
    ):
        raise PermissionDenied
    cursada = cursada_de(obj)
    if nuevo and not isinstance(obj, Cursada) and cursada and cursada.desactivada_en is not None:
        raise ValidationError("No se pueden crear registros en una cursada desactivada.")
    if not nuevo and isinstance(obj, Cursada) and anterior.desactivada_en is not None:
        raise ValidationError("No se puede modificar una cursada desactivada.")
    if nuevo and isinstance(obj, Turno) and obj.actividad.estado == "cancelado":
        raise ValidationError("No se pueden crear turnos en una actividad cancelada.")
    antes = instantanea(anterior) if anterior else None
    obj.full_clean(exclude=["comisiones"] if isinstance(obj, Turno) else None)
    obj.save()
    if isinstance(obj, Turno):
        TurnoComision.objects.filter(turno=obj).delete()
        for comision in form.cleaned_data["comisiones"]:
            vinculo = TurnoComision(
                turno=obj, comision=comision,
                tipo_vinculo="habilitada" if obj.es_recuperacion else "habitual",
            )
            vinculo.full_clean()
            vinculo.save()
        if nuevo:
            docente_para_asignar = docente_asignado if admin else (
                user.perfilusuario if asignarme else None
            )
            if docente_para_asignar is not None:
                catedra_turno = obj.actividad.unidad.cursada.catedra
                if (
                    docente_para_asignar.rol != PerfilUsuario.Rol.DOCENTE
                    or docente_para_asignar.desactivado_en is not None
                    or not MembresiaDocente.objects.filter(
                        docente=docente_para_asignar, catedra=catedra_turno,
                    ).exists()
                ):
                    raise ValidationError(
                        "El docente seleccionado debe estar asociado a la cátedra del turno."
                    )
                AsignacionDocente.objects.get_or_create(
                    docente=docente_para_asignar,
                    comision=form.cleaned_data["comisiones"].first(),
                    unidad=obj.actividad.unidad, turno=obj,
                    defaults={"modalidad": "fija"},
                )
    if isinstance(obj, Catedra):
        _auditar_catedra(user, obj, antes)
        if nuevo:
            _crear_cursada_actual(user, obj)
    else:
        if isinstance(obj, Actividad):
            operacion = "RF09.1" if nuevo else "RF09.3"
        elif isinstance(obj, Turno) and obj.es_recuperacion:
            operacion = "RF23"
        else:
            operacion = "alta_academica" if nuevo else "edicion_academica"
        auditar(user, obj, operacion, antes, instantanea(obj))
    return obj


@transaction.atomic
def eliminar_actividad(user, pk):
    exigir_gestion(user, "actividades")
    obj = alcance(user, Actividad).select_for_update().get(pk=pk)
    if CambioTransitorio.objects.filter(actividad=obj).exists():
        raise ValidationError("La actividad tiene SCT vinculados. Coordiná la baja con el módulo de cambios.")
    antes = instantanea(obj)
    obj.estado = "cancelado"
    obj.save(update_fields=["estado"])
    auditar(user, obj, "RF09.2", antes, instantanea(obj))


@transaction.atomic
def eliminar_turno(user, pk):
    exigir_gestion(user, "turnos")
    list(Catedra.objects.filter(
        pk__in=catedras_visibles(user).values("pk"),
    ).select_for_update().order_by("pk"))
    obj = alcance(user, Turno).select_for_update().select_related(
        "actividad__unidad__cursada__catedra",
    ).get(pk=pk)
    motivo = motivo_no_eliminar_turno(obj)
    if motivo:
        raise ValidationError(motivo)
    antes = instantanea(obj)
    catedra = catedra_de(obj)
    turno_id = obj.pk
    try:
        TurnoComision.objects.filter(turno=obj).delete()
        obj.delete()
    except ProtectedError:
        raise ValidationError(
            "No se puede eliminar el turno porque tiene registros académicos asociados."
        )
    p = perfil(user)
    EventoAuditoria.objects.create(
        catedra=catedra, actor=user, rol_actor=p.rol,
        operacion="baja_turno", entidad="turno", entidad_id=turno_id,
        antes=antes,
    )


def cupos(turno):
    regulares = set(Inscripcion.objects.filter(
        comision__turnocomision__turno=turno,
        comision__turnocomision__tipo_vinculo="habitual",
        fecha_baja__isnull=True,
    ).values_list("pk", flat=True))
    cambios = CambioTransitorio.objects.filter(
        Q(estado__in=["activo", "efectivo"]) | Q(reubicacion_pendiente=True),
    )
    salen = set(cambios.filter(turno_origen=turno).values_list("inscripcion_id", flat=True))
    entran = set(cambios.filter(
        turno_destino=turno, reubicacion_pendiente=False,
    ).values_list("inscripcion_id", flat=True))
    plazas = turno.capacidad - len((regulares - salen) | entran)
    limite = turno.limite_sct
    if limite is None:
        limite = turno.actividad.unidad.cursada.catedra.limite_sct_por_defecto
    disponible = plazas if limite is None else min(plazas, limite - len(entran))
    return plazas, max(0, disponible)


def inscripciones_alumno(user):
    p = perfil(user)
    if p.rol != PerfilUsuario.Rol.ALUMNO:
        raise PermissionDenied
    return Inscripcion.objects.filter(
        alumno=p, fecha_baja__isnull=True, cursada__desactivada_en__isnull=True,
    )


def inscripciones_demo():
    """Devuelve las inscripciones de ejemplo del primer alumno ficticio."""
    usuario, legajo = COMISIONES_DEMO["1"]
    return Inscripcion.objects.filter(
        cursada__catedra__codigo__in=CODIGOS_CATEDRAS_DEMO,
        alumno__rol=PerfilUsuario.Rol.ALUMNO,
        alumno__usuario__username=usuario,
        alumno__legajo=legajo,
        alumno__correo=f"{usuario}@example.com",
        fecha_baja__isnull=True,
    )


def cronograma_alumno(user, cursada_id=None):
    return cronograma_inscripciones(inscripciones_alumno(user), cursada_id)[1]


def apertura_unidad(catedra, unidad):
    """Devuelve cuándo se habilita la unidad, aplicando primero su política opcional."""
    if unidad.dias_anticipacion_visualizacion is not None:
        return timezone.make_aware(
            datetime.combine(unidad.fecha_inicio, time.min),
        ) - timedelta(days=unidad.dias_anticipacion_visualizacion)
    # Compatibilidad con unidades creadas antes del cambio, que guardan una fecha absoluta.
    if unidad.apertura_sct is not None:
        return unidad.apertura_sct
    if catedra.dias_apertura is None:
        return None
    return timezone.make_aware(
        datetime.combine(unidad.fecha_inicio, time.min),
    ) - timedelta(days=catedra.dias_apertura)


def minutos_anticipacion_sct(catedra, unidad):
    """Devuelve el límite de solicitud/cancelación de la unidad o el de su cátedra."""
    if unidad.anticipacion_minutos_sct is not None:
        return unidad.anticipacion_minutos_sct
    return catedra.anticipacion_minutos


def _unidades_visibles(cursadas, ahora):
    """Devuelve hasta dos unidades abiertas que todavía no terminaron."""
    unidades = Unidad.objects.filter(cursada_id__in=cursadas).select_related(
        "cursada__catedra",
    ).order_by("cursada_id", "numero")
    fecha = timezone.localdate(ahora)
    visibles = []
    for _, unidades_de_cursada in groupby(unidades, key=lambda unidad: unidad.cursada_id):
        habilitadas = []
        anterior = None
        for unidad in unidades_de_cursada:
            catedra = unidad.cursada.catedra
            apertura = apertura_unidad(catedra, unidad)
            abierta = ahora >= apertura if apertura is not None else (
                fecha >= unidad.fecha_inicio
                and (anterior is None or fecha >= anterior.fecha_fin)
            )
            if fecha <= unidad.fecha_fin and abierta:
                habilitadas.append(unidad)
            anterior = unidad
        visibles.extend(habilitadas[-2:])
    return visibles


def _docentes_por_turno(turnos):
    """Nombre del docente asignado a cada turno (fija por comisión/unidad o rotativa)."""
    if not turnos:
        return {}
    turno_ids = [turno.pk for turno in turnos]
    unidad_ids = {turno.actividad.unidad_id for turno in turnos}
    comision_ids = {
        vinculo.comision_id for turno in turnos for vinculo in turno.turnocomision_set.all()
    }
    asignaciones = AsignacionDocente.objects.filter(
        unidad_id__in=unidad_ids,
        docente__rol=PerfilUsuario.Rol.DOCENTE,
        docente__desactivado_en__isnull=True,
    ).filter(
        Q(turno_id__in=turno_ids)
        | Q(
            modalidad=AsignacionDocente.Modalidad.FIJA,
            turno__isnull=True,
            comision_id__in=comision_ids,
        )
    ).select_related("docente__usuario")
    resultado = {}
    for turno in turnos:
        comisiones = {vinculo.comision_id for vinculo in turno.turnocomision_set.all()}
        nombres = {}
        for asignacion in asignaciones:
            if asignacion.unidad_id != turno.actividad.unidad_id:
                continue
            aplica = asignacion.turno_id == turno.pk or (
                asignacion.modalidad == AsignacionDocente.Modalidad.FIJA
                and asignacion.turno_id is None
                and asignacion.comision_id in comisiones
            )
            if aplica:
                usuario = asignacion.docente.usuario
                nombre = (
                    usuario.get_full_name().strip()
                    or asignacion.docente.correo
                    or usuario.get_username()
                )
                nombres[asignacion.docente_id] = nombre
        resultado[turno.pk] = sorted(nombres.values())
    return resultado


def cronograma_inscripciones(inscripciones, cursada_id=None):
    ahora = timezone.now()
    if cursada_id is not None:
        inscripciones = inscripciones.filter(cursada_id=cursada_id)
    por_cursada = {
        inscripcion.cursada_id: inscripcion
        for inscripcion in inscripciones.select_related("comision")
    }
    unidades = _unidades_visibles(por_cursada, ahora)
    turnos = list(Turno.objects.filter(
        actividad__unidad_id__in=[unidad.pk for unidad in unidades],
        estado="habilitado", actividad__estado="habilitado",
    ).select_related(
        "actividad__unidad__cursada__catedra", "actividad__tipo",
    ).prefetch_related("turnocomision_set__comision").order_by("inicio"))
    docentes_por_turno = _docentes_por_turno(turnos)
    resultado = []
    for turno in turnos:
        unidad = turno.actividad.unidad
        catedra = unidad.cursada.catedra
        inscripcion = por_cursada[unidad.cursada_id]
        vinculos = list(turno.turnocomision_set.all())
        if turno.es_recuperacion and not any(
            v.comision_id == inscripcion.comision_id and v.tipo_vinculo == TurnoComision.Vinculo.HABILITADA
            for v in vinculos
        ):
            continue
        comisiones = sorted(
            v.comision.numero for v in vinculos if v.tipo_vinculo == TurnoComision.Vinculo.HABITUAL
        )
        habitual = any(
            v.comision_id == inscripcion.comision_id and v.tipo_vinculo == TurnoComision.Vinculo.HABITUAL
            for v in vinculos
        )
        if turno.inicio <= ahora:
            disponibles, habilitado = 0, False
            estado = "Turno pasado" if turno.fin <= ahora else "Turno en curso"
        else:
            apertura = apertura_unidad(catedra, unidad)
            cierre = turno.inicio
            if unidad.cierre_sct:
                cierre = min(cierre, unidad.cierre_sct)
            _, disponibles = cupos(turno)
            existente = CambioTransitorio.objects.filter(
                inscripcion=inscripcion, actividad=turno.actividad, estado="activo",
            ).exists()
            configurado = apertura is not None and catedra.limite_sct_por_defecto is not None
            habilitado = configurado and apertura <= ahora < cierre and disponibles > 0 and not habitual and not existente
            estado = (
                "Turno habitual" if habitual else
                "Disponible para SCT" if habilitado else
                "Ya tenés un SCT activo" if existente else
                "Sin cupo" if disponibles == 0 else "Fuera de ventana o política pendiente"
            )
        resultado.append({
            "turno": turno, "habitual": habitual, "disponibles": disponibles,
            "comision_habitual": inscripcion.comision.numero,
            "comisiones": comisiones,
            "docentes": docentes_por_turno.get(turno.pk, []),
            "habilitado": habilitado,
            "estado": estado,
        })
    return unidades, resultado


@transaction.atomic
def guardar_catedra(user, form):
    creando = form.instance.pk is None
    if creando:
        if not es_admin(user):
            raise PermissionDenied("Solo administración puede crear cátedras.")
        antes = None
    else:
        exigir_gestion(user, "catedras")
        if not catedras_visibles(user).filter(pk=form.instance.pk).exists():
            raise PermissionDenied("No tenés permisos sobre esta cátedra.")
        antes = instantanea(Catedra.objects.get(pk=form.instance.pk))
    catedra = form.save()
    _auditar_catedra(user, catedra, antes)
    if creando:
        _crear_cursada_actual(user, catedra)
    return catedra


@transaction.atomic
def eliminar_catedra(user, catedra):
    if not es_admin(user):
        raise PermissionDenied("Solo administración puede eliminar cátedras.")
    catedra = Catedra.objects.select_for_update().get(pk=catedra.pk)
    if Inscripcion.objects.filter(cursada__catedra=catedra, fecha_baja__isnull=True).exists():
        raise ValidationError(
            "No se puede eliminar la cátedra porque tiene alumnos inscriptos. Primero debés dar de baja a los alumnos."
        )
    cursadas_activas = Cursada.objects.filter(catedra=catedra, desactivada_en__isnull=True)
    if (
        Comision.objects.filter(cursada__in=cursadas_activas).exists()
        or Unidad.objects.filter(cursada__in=cursadas_activas).exists()
        or Inscripcion.objects.filter(cursada__in=cursadas_activas).exists()
    ):
        raise ValidationError(
            "No se puede eliminar la cátedra porque tiene cursadas activas con registros académicos asociados. "
            "Primero desactivá todas sus cursadas."
        )
    if AsignacionDocente.objects.filter(
        Q(comision__cursada__catedra=catedra)
        | Q(unidad__cursada__catedra=catedra)
        | Q(turno__actividad__unidad__cursada__catedra=catedra)
    ).exists():
        raise ValidationError(
            "No se puede eliminar la cátedra porque tiene docentes asignados. "
            "Liberá esas asignaciones antes de eliminarla."
        )
    if CambioTransitorio.objects.filter(
        Q(inscripcion__cursada__catedra=catedra)
        | Q(actividad__unidad__cursada__catedra=catedra)
        | Q(turno_origen__actividad__unidad__cursada__catedra=catedra)
        | Q(turno_destino__actividad__unidad__cursada__catedra=catedra)
    ).exists():
        raise ValidationError(
            "No se puede eliminar la cátedra porque tiene cambios transitorios registrados "
            "y su historial debe conservarse."
        )
    antes = instantanea(catedra)
    catedra_id = catedra.pk
    try:
        IntentoFallidoSCT.objects.filter(
            Q(catedra=catedra) | Q(actividad__unidad__cursada__catedra=catedra),
        ).delete()
        TurnoComision.objects.filter(
            turno__actividad__unidad__cursada__catedra=catedra,
        ).delete()
        Inscripcion.objects.filter(cursada__catedra=catedra).delete()
        Turno.objects.filter(actividad__unidad__cursada__catedra=catedra).delete()
        Actividad.objects.filter(unidad__cursada__catedra=catedra).delete()
        Unidad.objects.filter(cursada__catedra=catedra).delete()
        Comision.objects.filter(cursada__catedra=catedra).delete()
        Cursada.objects.filter(catedra=catedra).delete()
        MembresiaDocente.objects.filter(catedra=catedra).delete()
        catedra.delete()
    except ProtectedError:
        raise ValidationError(
            "No se puede eliminar la cátedra porque tiene comisiones, unidades, alumnos o registros académicos asociados."
        )
    p = perfil(user)
    EventoAuditoria.objects.create(
        actor=user,
        rol_actor=p.rol,
        operacion="eliminar_catedra",
        entidad="catedra",
        entidad_id=catedra_id,
        antes=antes,
    )


@transaction.atomic
def desactivar_cursada(user, pk):
    """Desactiva una cursada y libera las asignaciones docentes asociadas."""
    exigir_gestion(user, "cursadas")
    cursada = alcance(user, Cursada).select_for_update().get(pk=pk)
    if cursada.desactivada_en is not None:
        raise ValidationError("La cursada ya está desactivada.")
    asignaciones = list(
        AsignacionDocente.objects.select_for_update().filter(
            Q(comision__cursada=cursada)
            | Q(unidad__cursada=cursada)
            | Q(turno__actividad__unidad__cursada=cursada),
        ).order_by("pk")
    )
    antes = instantanea(cursada)
    cursada.desactivada_en = timezone.now()
    cursada.save(update_fields=["desactivada_en"])
    for asignacion in asignaciones:
        estado_anterior = instantanea(asignacion)
        asignacion_id = asignacion.pk
        asignacion.delete()
        EventoAuditoria.objects.create(
            catedra=cursada.catedra,
            actor=user,
            rol_actor=perfil(user).rol,
            operacion="RF22_baja",
            entidad="asignaciondocente",
            entidad_id=asignacion_id,
            antes=estado_anterior,
            justificacion=f"Liberada automáticamente al desactivar la cursada «{cursada.periodo}».",
        )
    auditar(user, cursada, "desactivar_cursada", antes=antes, despues=instantanea(cursada))
    return cursada
