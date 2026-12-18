"""Pantallas del módulo docente: turnos (RF15), listado CSV (RF16), asignaciones (RF22)
y operaciones sobre cambios transitorios (RF10, RF19, RF20).

Las reglas de negocio y los permisos viven en SCT.services.docentes y SCT.services.sct_admin.
"""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_http_methods, require_safe

from SCT.forms.docentes import (
    DocenteAsignacionForm, ExcepcionalForm, FilasAsignacionFormSet, FiltroTurnosForm, MotivoForm,
    SelectorCatedraForm,
    SuspensionForm,
)
from SCT.models import (
    Actividad, AsignacionDocente, CambioTransitorio, Inscripcion, Turno, TurnoComision,
)
from SCT.models.academico import EstadoCronograma
from SCT.services.academico import motivo_no_eliminar_turno
from SCT.services import docentes as doc
from SCT.services.docentes import ErrorAsignacionFilas
from SCT.services import sct_admin as adm
from SCT.services.academico import es_admin, motivo_no_editar_turno
from SCT.views.usuarios import restringida


def _turno_o_404(user, pk):
    # Un turno fuera del alcance del usuario es indistinguible de uno inexistente.
    try:
        return doc.turno_autorizado(user, pk)
    except Turno.DoesNotExist:
        raise Http404


def _numeros_comisiones(turno):
    return sorted(v.comision.numero for v in turno.turnocomision_set.all())


def _hora(valor):
    return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M")


# ---------------------------------------------------------------- RF15 / RF16
@restringida()
@require_safe
def turnos(request):
    form = FiltroTurnosForm(request.GET or None, user=request.user)
    desde, hasta = None, None
    catedra = unidad = tipo = None
    if form.is_valid():
        desde = form.cleaned_data["desde"]
        hasta = form.cleaned_data["hasta"]
        catedra = form.cleaned_data["catedra"]
        unidad = form.cleaned_data["unidad"]
        tipo = form.cleaned_data["tipo"]
    estado_turno = request.GET.get("estado", "habilitado")
    estados_validos = {valor for valor, _ in EstadoCronograma.choices}
    if estado_turno not in estados_validos:
        estado_turno = "habilitado"
    qs = doc.turnos_del_docente(request.user).select_related(
        "actividad__tipo", "actividad__unidad__cursada__catedra",
    ).prefetch_related("turnocomision_set__comision")
    if desde:
        qs = qs.filter(inicio__date__gte=desde)
    if catedra is not None:
        qs = qs.filter(actividad__unidad__cursada__catedra=catedra)
    if unidad is not None:
        qs = qs.filter(actividad__unidad=unidad)
    if tipo is not None:
        qs = qs.filter(actividad__tipo=tipo)
    if hasta:
        qs = qs.filter(inicio__date__lte=hasta)
    ahora = timezone.now()
    if estado_turno == EstadoCronograma.FINALIZADO:
        qs = qs.filter(
            Q(estado=EstadoCronograma.FINALIZADO)
            | Q(actividad__estado=EstadoCronograma.FINALIZADO)
            | Q(
                estado=EstadoCronograma.HABILITADO,
                actividad__estado=EstadoCronograma.HABILITADO,
                fin__lte=ahora,
            )
        )
    elif estado_turno == EstadoCronograma.HABILITADO:
        qs = qs.filter(
            estado=EstadoCronograma.HABILITADO,
            actividad__estado=EstadoCronograma.HABILITADO,
            fin__gt=ahora,
        )
    elif estado_turno in (EstadoCronograma.SUSPENDIDO, EstadoCronograma.CANCELADO):
        qs = qs.filter(
            Q(estado=estado_turno) | Q(actividad__estado=estado_turno)
        )
    else:
        qs = qs.filter(estado=estado_turno)
    qs = qs.order_by("inicio", "pk")
    paginador = Paginator(qs, 12)
    pagina_solicitada = request.GET.get("pagina")
    if pagina_solicitada:
        pagina = paginador.get_page(pagina_solicitada)
    else:
        pagina = paginador.get_page(1)
    for turno in pagina:
        turno.numeros = _numeros_comisiones(turno)
        turno.catedra_id = turno.actividad.unidad.cursada.catedra_id
        turno.actividad_estado = turno.actividad.estado
        turno.motivo_no_editar = motivo_no_editar_turno(turno)
        turno.motivo_no_eliminar = motivo_no_eliminar_turno(turno)
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return render(request, "docentes/turnos.html", {
        "formulario": form, "pagina": pagina, "consulta": consulta.urlencode(), "desde": desde,
        "es_admin": es_admin(request.user),
        "catedras_disponibles": form.fields["catedra"].queryset.exists(),
        "estado_turno": estado_turno,
        "estados_turno": EstadoCronograma.choices,
    })


@restringida()
@require_safe
def crear_turno_recurso(request):
    form = SelectorCatedraForm(request.GET or None, user=request.user)
    cursada = form.cleaned_data.get("cursada") if form.is_valid() else None
    catedra = cursada.catedra if cursada else None
    return render(request, "docentes/turnos_crear.html", {
        "formulario": form,
        "cursada": cursada,
        "catedra": catedra,
        "cursadas_disponibles": form.fields["cursada"].queryset.exists(),
        "es_admin": es_admin(request.user),
    })


@restringida()
@require_safe
def turno_detalle(request, pk):
    turno = _turno_o_404(request.user, pk)
    regulares, externos = doc.esperados(turno)
    return render(request, "docentes/turno_detalle.html", {
        "turno": turno, "numeros": _numeros_comisiones(turno),
        "regulares": regulares, "externos": externos,
        "total": len(regulares) + len(externos),
        "puede_suspender": turno.estado_visible not in ("cancelado", "finalizado")
                           and turno.fin > timezone.now(),
    })


@restringida()
@require_safe
def exportar(request, pk):
    turno = _turno_o_404(request.user, pk)
    contenido = doc.exportar_csv(request.user, turno.pk)
    respuesta = HttpResponse(contenido.encode("utf-8-sig"), content_type="text/csv; charset=utf-8")
    nombre = f"turno-{turno.pk}-{timezone.localtime(turno.inicio):%Y%m%d}.csv"
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


# ---------------------------------------------------------------- RF22
# Al fallar una fila solo se vacía el campo implicado y lo que depende de él.
DEPENDIENTES_DE_FILA = {
    "catedra": ("catedra", "comision", "unidad", "turno"),
    "comision": ("comision", "turno"),
    "unidad": ("unidad", "turno"),
    "turno": ("turno",),
}


def _marcar_errores_de_filas(filas, datos, errores):
    for error in errores:
        fila = filas.forms[error["fila"]]
        campo = error["campo"]
        fila.add_error(campo, error["mensaje"])
        for nombre in DEPENDIENTES_DE_FILA.get(campo, ()):
            datos[f"{fila.prefix}-{nombre}"] = ""


@restringida(admin=True)
@require_http_methods(["GET", "POST"])
def asignaciones(request):
    datos = request.POST.copy() if request.method == "POST" else None
    form = DocenteAsignacionForm(datos)
    filas = FilasAsignacionFormSet(datos, prefix="filas")
    if request.method == "POST" and form.is_valid() and filas.is_valid():
        cargadas = [
            {
                "indice": indice,
                "comision_ids": [c.pk for c in f.cleaned_data["comision"]],
                "unidad_ids": [u.pk for u in f.cleaned_data["unidad"]],
                "modalidad": f.cleaned_data["modalidad"],
                "turno_id": f.cleaned_data["turno"].pk if f.cleaned_data.get("turno") else None,
            }
            for indice, f in enumerate(filas.forms) if f.cleaned_data
        ]
        try:
            creadas = doc.asignar_docente_por_filas(
                request.user, form.cleaned_data["docente"].pk, cargadas,
            )
        except ErrorAsignacionFilas as exc:
            _marcar_errores_de_filas(filas, datos, exc.errores)
            form.add_error(None, "Revisá las filas marcadas. No se guardó ninguna asignación.")
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(
                request,
                f"Se registr{'ó' if len(creadas) == 1 else 'aron'} {len(creadas)} "
                f"asignaci{'ón' if len(creadas) == 1 else 'ones'}.",
            )
            return redirect("SCT:asignaciones")
    lista = AsignacionDocente.objects.select_related(
        "docente__usuario", "comision__cursada__catedra", "unidad", "turno__actividad",
    ).order_by("-pk")
    pagina = Paginator(lista, 12).get_page(request.GET.get("pagina"))
    return render(request, "docentes/asignaciones.html", {
        "formulario": form, "filas": filas, "pagina": pagina,
    })


# ---------------------------------------------------------------- RF19
def _resumen_cambio(c):
    a = c.inscripcion.alumno
    return [
        f"Estudiante: {a.usuario.last_name}, {a.usuario.first_name} (legajo {a.legajo or '—'})",
        f"Actividad: {c.actividad.nombre} · {c.actividad.unidad.cursada.catedra.nombre}",
        f"Turno de origen: {_hora(c.turno_origen.inicio)} · {c.turno_origen.aula}",
        f"Turno de destino: {_hora(c.turno_destino.inicio)} · {c.turno_destino.aula}",
    ]


@restringida()
@require_safe
def cambios(request):
    buscar = request.GET.get("buscar", "").strip()[:100]
    base = adm.cambios_en_alcance(request.user)
    qs = base.filter(estado=CambioTransitorio.Estado.ACTIVO, turno_destino__inicio__gt=timezone.now())
    for palabra in buscar.split():
        qs = qs.filter(
            Q(inscripcion__alumno__legajo__icontains=palabra)
            | Q(inscripcion__alumno__usuario__first_name__icontains=palabra)
            | Q(inscripcion__alumno__usuario__last_name__icontains=palabra)
        )
    pagina = Paginator(qs.order_by("turno_destino__inicio", "pk"), 12).get_page(request.GET.get("pagina"))
    pendientes = base.filter(reubicacion_pendiente=True).order_by("-fecha_cancelacion", "-pk")[:50]
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return render(request, "docentes/cambios.html", {
        "pagina": pagina, "pendientes": pendientes, "buscar": buscar,
        "consulta": consulta.urlencode(),
    })


@restringida()
@require_http_methods(["GET", "POST"])
def cancelar_cambio(request, pk):
    try:
        cambio = adm.cambio_en_alcance(request.user, pk)
    except CambioTransitorio.DoesNotExist:
        raise Http404
    form = MotivoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            resultado = adm.cancelar_sct_administrativo(request.user, pk, form.cleaned_data["motivo"])
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            if resultado.reubicacion_pendiente:
                messages.warning(
                    request, "Cambio cancelado. El turno de origen no tiene lugar: "
                    "el estudiante quedó pendiente de reubicación.",
                )
            else:
                messages.success(request, "Cambio cancelado. El estudiante vuelve a su turno de origen.")
            return redirect("SCT:docente_cambios")
    return render(request, "docentes/accion.html", {
        "titulo": "Cancelar cambio transitorio", "resumen": _resumen_cambio(cambio),
        "advertencia": "Si el turno de origen no tiene lugar, el estudiante queda pendiente de reubicación.",
        "formulario": form, "boton": "Cancelar cambio", "peligro": True,
        "volver": "SCT:docente_cambios",
    })


# ---------------------------------------------------------------- RF10
def _avisar_suspension(request, resultado):
    messages.success(request, f"Estado actualizado. Cambios cancelados: {resultado['cancelados']}.")
    if resultado["pendientes"]:
        messages.warning(
            request, f"{resultado['pendientes']} estudiante(s) quedaron pendientes de reubicación.",
        )


@restringida()
@require_http_methods(["GET", "POST"])
def suspender_turno(request, pk):
    try:
        turno = adm.turno_en_alcance(request.user, pk)
    except Turno.DoesNotExist:
        raise Http404
    form = SuspensionForm(request.POST or None)
    if turno.estado == EstadoCronograma.SUSPENDIDO:
        if request.method == "POST" and form.is_valid():
            turno.estado = EstadoCronograma.HABILITADO
            turno.save(update_fields=["estado"])
            messages.success(request, "El turno fue rehabilitado.")
            return redirect("SCT:docente_turnos")
        form.fields["motivo"].required = False
        form.initial["motivo"] = ""
        return render(request, "docentes/accion.html", {
            "titulo": "Rehabilitar turno",
            "resumen": [
                f"Actividad: {turno.actividad.nombre} · {turno.actividad.unidad.cursada.catedra.nombre}",
                f"Turno: {_hora(turno.inicio)} · {turno.aula}",
                f"Estado actual: {turno.get_estado_display()}",
            ],
            "formulario": form, "boton": "Rehabilitar", "volver": "SCT:docente_turnos",
            "rehabilitar": True,
        })
    if request.method == "POST" and form.is_valid():
        if form.cleaned_data["estado"] != EstadoCronograma.SUSPENDIDO:
            form.add_error(None, "La única suspensión disponible es Suspender.")
            return render(request, "docentes/accion.html", {"titulo": "Suspender turno", "formulario": form})
        try:
            resultado = adm.suspender_turno_y_cancelar_sct(
                request.user, pk, form.cleaned_data["estado"], form.cleaned_data["motivo"],
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            _avisar_suspension(request, resultado)
            return redirect("SCT:docente_turnos")
    return render(request, "docentes/accion.html", {
        "titulo": "Suspender turno",
        "resumen": [
            f"Actividad: {turno.actividad.nombre} · {turno.actividad.unidad.cursada.catedra.nombre}",
            f"Turno: {_hora(turno.inicio)} · {turno.aula}",
            f"Estado actual: {turno.get_estado_display()}",
        ],
        "advertencia": "Se deshabilitan nuevas solicitudes hacia este turno y se cancelan "
                       "automáticamente los cambios transitorios que iban hacia él.",
        "formulario": form, "boton": "Confirmar", "peligro": True, "volver": "SCT:docente_turnos",
        "mostrar_botones_estado": True, "estado_actual": turno.estado,
        "opciones_suspension": True,
        "actividad_id": turno.actividad_id,
        "titulo_suspender": "¿Suspender el turno?",
        "mensaje_suspender": "El turno quedará suspendido y se cancelarán los SCT activos "
                             "que iban hacia él.",
        "titulo_suspender_actividad": "¿Suspender la actividad completa?",
        "mensaje_suspender_actividad": "Todos los turnos de la actividad quedarán suspendidos "
                                       "y se cancelarán sus SCT activos.",
    })


@restringida()
@require_http_methods(["GET", "POST"])
def suspender_actividad(request, pk):
    try:
        actividad = adm.actividad_en_alcance(request.user, pk)
    except Actividad.DoesNotExist:
        raise Http404
    form = SuspensionForm(request.POST or None)
    if actividad.estado == EstadoCronograma.SUSPENDIDO:
        if request.method == "POST" and form.is_valid():
            actividad.estado = EstadoCronograma.HABILITADO
            actividad.save(update_fields=["estado"])
            messages.success(request, "La actividad completa fue rehabilitada.")
            return redirect("SCT:docente_turnos")
        form.fields["motivo"].required = False
        form.initial["motivo"] = ""
        return render(request, "docentes/accion.html", {
            "titulo": "Rehabilitar actividad completa",
            "resumen": [
                f"Actividad: {actividad.nombre} · {actividad.unidad.cursada.catedra.nombre} · Unidad {actividad.unidad.numero}",
                f"Estado actual: {actividad.get_estado_display()}",
            ],
            "formulario": form, "boton": "Rehabilitar", "volver": "SCT:docente_turnos",
            "rehabilitar": True,
        })
    if request.method == "POST" and form.is_valid():
        try:
            resultado = adm.suspender_actividad_y_cancelar_sct(
                request.user, pk, form.cleaned_data["estado"], form.cleaned_data["motivo"],
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            _avisar_suspension(request, resultado)
            return redirect("SCT:docente_turnos")
    return render(request, "docentes/accion.html", {
        "titulo": "Suspender actividad completa",
        "resumen": [
            f"Actividad: {actividad.nombre} · {actividad.unidad.cursada.catedra.nombre} · Unidad {actividad.unidad.numero}",
            f"Estado actual: {actividad.get_estado_display()}",
        ],
        "advertencia": "Afecta a todos los turnos de la actividad: se cancelan todos sus cambios "
                       "transitorios activos.",
        "formulario": form, "boton": "Confirmar", "peligro": True, "volver": "SCT:docente_turnos",
        "mostrar_botones_estado": True, "estado_actual": actividad.estado,
        "titulo_suspender": "¿Suspender la actividad completa?",
        "mensaje_suspender": "La actividad y todos sus turnos quedarán suspendidos; se cancelarán "
                             "sus SCT activos.",
    })


# ---------------------------------------------------------------- RF20
@restringida()
@require_safe
def buscar_estudiantes_excepcional(request):
    termino = request.GET.get("q", "").strip()[:100]
    turno_id = request.GET.get("turno", "")
    if len(termino) < 2 or not turno_id.isdigit():
        return JsonResponse({"resultados": []})
    try:
        turno = adm.turno_en_alcance(request.user, turno_id)
    except Turno.DoesNotExist:
        raise Http404

    cursada = turno.actividad.unidad.cursada
    ahora = timezone.now()
    if (
        turno.estado != "habilitado" or turno.actividad.estado != "habilitado"
        or turno.inicio <= ahora or cursada.desactivada_en is not None
    ):
        return JsonResponse({"resultados": []})
    unidad_id = request.GET.get("unidad")
    fecha = parse_date(request.GET.get("fecha", ""))
    if (
        request.GET.get("cursada") not in (None, "", str(cursada.pk))
        or unidad_id not in (None, "", str(turno.actividad.unidad_id))
        or (request.GET.get("fecha") and fecha != timezone.localtime(turno.inicio).date())
    ):
        return JsonResponse({"resultados": []})

    inscripciones = Inscripcion.objects.filter(
        cursada=cursada,
        fecha_baja__isnull=True,
        alumno__desactivado_en__isnull=True,
    )
    comisiones_origen = TurnoComision.objects.filter(
        turno__actividad=turno.actividad,
        tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
    ).values("comision_id")
    inscripciones = inscripciones.filter(comision_id__in=comisiones_origen)
    if turno.es_recuperacion:
        comisiones = TurnoComision.objects.filter(
            turno=turno, tipo_vinculo=TurnoComision.Vinculo.HABILITADA,
        ).values("comision_id")
        inscripciones = inscripciones.filter(comision_id__in=comisiones)
    else:
        comisiones_destino = TurnoComision.objects.filter(
            turno=turno, tipo_vinculo=TurnoComision.Vinculo.HABITUAL,
        ).values("comision_id")
        inscripciones = inscripciones.exclude(comision_id__in=comisiones_destino)

    cambios_activos = CambioTransitorio.objects.filter(
        actividad=turno.actividad, estado=CambioTransitorio.Estado.ACTIVO,
    ).values("inscripcion_id")
    inscripciones = inscripciones.exclude(pk__in=cambios_activos)
    for palabra in termino.replace(",", " ").split():
        inscripciones = inscripciones.filter(
            Q(alumno__legajo__icontains=palabra)
            | Q(alumno__usuario__first_name__icontains=palabra)
            | Q(alumno__usuario__last_name__icontains=palabra)
        )

    resultados = [
        {
            "legajo": inscripcion.alumno.legajo,
            "nombre": (
                f"{inscripcion.alumno.usuario.last_name}, "
                f"{inscripcion.alumno.usuario.first_name}"
            ).strip(", "),
        }
        for inscripcion in inscripciones.select_related(
            "alumno__usuario",
        ).order_by(
            "alumno__usuario__last_name", "alumno__usuario__first_name", "alumno__legajo",
        )[:10]
    ]
    return JsonResponse({"resultados": resultados})


@restringida()
@require_http_methods(["GET", "POST"])
def cambio_excepcional(request):
    filtros = request.POST if request.method == "POST" else request.GET
    iniciales = {
        nombre: filtros.get(nombre)
        for nombre in ("cursada", "unidad", "fecha")
        if filtros.get(nombre)
    }
    form = ExcepcionalForm(
        request.POST or None, actor=request.user, initial=iniciales,
    )
    if request.method == "POST" and form.is_valid():
        turno = form.cleaned_data["turno"]
        try:
            inscripcion = adm.inscripcion_por_legajo(request.user, form.cleaned_data["legajo"], turno)
            adm.crear_sct_excepcional(
                request.user, inscripcion.pk, turno.pk, form.cleaned_data["justificacion"],
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Cambio excepcional registrado.")
            return redirect("SCT:docente_cambios")
    return render(request, "docentes/accion.html", {
        "titulo": "Cambio excepcional (sobrecupo)",
        "resumen": [],
        "advertencia": "Omite el control de cupos y puede generar sobrecupo. Queda registrado "
                       "como cambio forzado, con tu usuario y la justificación.",
        "formulario": form, "boton": "Registrar cambio", "peligro": False,
        "filtrar_turnos_excepcionales": True,
        "modal_confirmacion": True,
        "titulo_confirmacion": "¿Registrar cambio excepcional?",
        "mensaje_confirmacion": (
            "Se registrará el cambio con sobrecupo y quedará asentada la justificación."
        ),
        "volver": "SCT:docente_cambios",
    })
