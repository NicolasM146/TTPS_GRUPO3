from django import forms
from django.contrib.auth import BACKEND_SESSION_KEY
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from SCT.acceso_demo import BACKEND_DEMO, acceso_local, habilitado, sesion_demo
from SCT.forms.academico import formulario
from SCT.models import (
    Actividad, Catedra, Comision, Cursada, Inscripcion, PerfilUsuario, Turno, Unidad,
)
from SCT.models.academico import EstadoCronograma
from SCT.services.academico import (
    FILTROS_CURSADA_ACTIVA, MODELOS, catedras_visibles, cronograma_inscripciones,
    desactivar_cursada, eliminar_actividad, eliminar_catedra, eliminar_turno, es_admin,
    exigir_gestion, guardar, guardar_catedra, inscripciones_alumno,
    motivo_no_editar_turno, motivo_no_eliminar_turno, perfil,
)
from SCT.services import sct_admin as adm
from SCT.views.usuarios import restringida


@require_safe
@never_cache
def cronograma(request):
    demo = False
    mostrar_cierre_demo = False
    if request.session.get(BACKEND_SESSION_KEY) == BACKEND_DEMO and not habilitado():
        raise PermissionDenied("El acceso demo no está disponible fuera de desarrollo.")
    if request.user.is_authenticated:
        alumno = perfil(request.user)
        if alumno.rol != PerfilUsuario.Rol.ALUMNO:
            raise PermissionDenied("El cronograma personal está disponible para estudiantes.")
        mostrar_cierre_demo = sesion_demo(request)
        inscripciones = inscripciones_alumno(request.user)
    elif acceso_local(request):
        return redirect("SCT:ingresar_demo")
    else:
        return redirect(f"{reverse('SCT:inicio')}?next={request.path}")

    materias = {
        str(inscripcion.cursada_id): inscripcion.cursada
        for inscripcion in inscripciones.select_related("cursada__catedra").order_by(
            "cursada__catedra__nombre", "-cursada__periodo", "cursada_id",
        )
    }
    cursada_pedida = request.GET.get("cursada")
    if cursada_pedida and cursada_pedida not in materias:
        raise Http404
    materia = materias.get(cursada_pedida) or next(iter(materias.values()), None)

    unidades, filas = cronograma_inscripciones(inscripciones, materia.pk) if materia else ([], [])

    destinos = {
        str(numero): numero
        for fila in filas if not fila["habitual"] and not fila["turno"].es_recuperacion
        for numero in fila["comisiones"]
    }
    destino = destinos.get(request.GET.get("destino"))

    actividades_por_unidad = {unidad.pk: {} for unidad in unidades}
    for fila in filas:
        actividad = fila["turno"].actividad
        actividades = actividades_por_unidad[actividad.unidad_id]
        if actividad.pk not in actividades:
            actividades[actividad.pk] = {
                "actividad": actividad, "comision": fila["comision_habitual"],
                "habituales": [], "alternativos": [], "recuperaciones": [],
            }
        grupo = actividades[actividad.pk]
        if fila["habitual"]:
            grupo["habituales"].append(fila)
        elif fila["turno"].es_recuperacion:
            grupo["recuperaciones"].append(fila)
        elif destino is None or destino in fila["comisiones"]:
            grupo["alternativos"].append(fila)

    return render(request, "cronograma/cronograma.html", {
        "bloques_unidades": [
            {"unidad": unidad, "actividades": actividades_por_unidad[unidad.pk].values()}
            for unidad in unidades
        ],
        "demo": demo,
        "mostrar_cierre_demo": mostrar_cierre_demo,
        "numeros_destino": sorted(destinos.values()), "destino": destino,
        "materias": materias.values(), "materia": materia, "alumno": alumno,
    })


@login_required
@never_cache
@require_safe
def materias(request):
    exigir_gestion(request.user, "catedras")
    buscar = (request.GET.get("buscar") or "").strip()
    qs = catedras_visibles(request.user).annotate(
        alumnos_activos=Count(
            "cursada__inscripcion",
            filter=Q(cursada__inscripcion__fecha_baja__isnull=True),
            distinct=True,
        ),
    ).order_by("nombre")
    if buscar:
        qs = qs.filter(Q(nombre__icontains=buscar) | Q(codigo__icontains=buscar))
    query = request.GET.copy()
    query.pop("pagina", None)
    pagina = Paginator(qs, 12).get_page(request.GET.get("pagina"))
    return render(request, "academico/materias.html", {
        "pagina": pagina,
        "buscar": buscar,
        "query": query.urlencode(),
        "es_admin": es_admin(request.user),
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def materia_form(request, pk=None):
    exigir_gestion(request.user, "catedras")
    if pk is None:
        if not es_admin(request.user):
            raise PermissionDenied("Solo administración puede crear cátedras.")
        catedra = None
        titulo = "Crear cátedra"
    else:
        catedra = get_object_or_404(catedras_visibles(request.user), pk=pk)
        titulo = f"Editar cátedra · {catedra.nombre}"
    form_cls = formulario("catedras")
    form = form_cls(request.POST or None, instance=catedra, user=request.user)
    if request.method == "POST" and form.is_valid():
        guardar_catedra(request.user, form)
        messages.success(
            request,
            f"Cátedra creada correctamente. Se creó la cursada {timezone.localdate().year}."
            if pk is None else "Cátedra actualizada correctamente.",
        )
        return redirect("SCT:materias")
    return render(request, "academico/materia_form.html", {
        "titulo": titulo,
        "formulario": form,
        "editando": pk is not None,
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def eliminar_materia(request, pk):
    if not es_admin(request.user):
        raise PermissionDenied("Solo administración puede eliminar cátedras.")
    catedra = get_object_or_404(Catedra, pk=pk)
    alumnos_activos = Inscripcion.objects.filter(
        cursada__catedra=catedra, fecha_baja__isnull=True,
    ).count()
    error = None
    if request.method == "POST":
        try:
            eliminar_catedra(request.user, catedra)
            messages.success(request, f"Cátedra «{catedra.nombre}» eliminada.")
            return redirect("SCT:materias")
        except ValidationError as exc:
            error = exc.messages[0]
    return render(request, "academico/materia_eliminar.html", {
        "catedra": catedra,
        "alumnos_activos": alumnos_activos,
        "error": error,
    })


RECURSOS_MATERIA = {
    "cursadas": ("cursada", "Cursada"),
    "comisiones": ("comisión", "Comisión"),
    "unidades": ("unidad", "Unidad"),
    "actividades": ("actividad", "Actividad"),
    "turnos": ("turno", "Turno"),
}
# Filtro de pertenencia a la cátedra por recurso.
FILTRO_MATERIA = {
    "cursadas": "catedra",
    "comisiones": "cursada__catedra",
    "unidades": "cursada__catedra",
    "actividades": "unidad__cursada__catedra",
    "turnos": "actividad__unidad__cursada__catedra",
}
# Campos relacionales que deben limitarse a la cátedra.
RESTRICCION_CAMPOS = {
    ("cursadas", "catedra"): "pk",
    ("comisiones", "cursada"): "catedra",
    ("unidades", "cursada"): "catedra",
    ("actividades", "unidad"): "cursada__catedra",
    ("turnos", "actividad"): "unidad__cursada__catedra",
    ("turnos", "comisiones"): "cursada__catedra",
}


def _estructura_materia(catedra, cursadas=None):
    """Cursadas → comisiones y unidades → actividades → turnos de una cátedra."""
    if cursadas is None:
        cursadas = Cursada.objects.filter(catedra=catedra)
    hoy = timezone.localdate()
    resultado = []
    for cursada in cursadas:
        comisiones = [
            {
                "obj": comision,
                "alumnos": Inscripcion.objects.filter(
                    comision=comision, fecha_baja__isnull=True,
                ).count(),
            }
            for comision in Comision.objects.filter(cursada=cursada).order_by("numero")
        ]
        unidades = []
        for unidad in Unidad.objects.filter(cursada=cursada).order_by("numero"):
            actividades = []
            for actividad in Actividad.objects.filter(unidad=unidad).select_related(
                "tipo",
            ).order_by("nombre"):
                turnos_todos = [
                    {
                        "obj": turno,
                        "comisiones": sorted(
                            turno.comisiones.values_list("numero", flat=True),
                        ),
                        "motivo_no_editar": motivo_no_editar_turno(turno),
                        "motivo_no_eliminar": motivo_no_eliminar_turno(turno),
                    }
                    for turno in Turno.objects.filter(actividad=actividad).order_by("inicio")
                ]
                turnos = turnos_todos
                actividades.append({
                    "obj": actividad,
                    "turnos": turnos,
                    "turnos_todos": turnos_todos,
                    "turnos_habituales": [turno for turno in turnos if not turno["obj"].es_recuperacion],
                    "turnos_recuperacion": [turno for turno in turnos if turno["obj"].es_recuperacion],
                })
            unidades.append({"obj": unidad, "actividades": actividades})
        resultado.append({
            "obj": cursada,
            "comisiones": comisiones,
            "unidades": unidades,
            "cierre_pasado": cursada.cierre_pasado(hoy),
        })
    return resultado


@login_required
@never_cache
@require_safe
def materia_detalle(request, pk):
    exigir_gestion(request.user, "catedras")
    catedra = get_object_or_404(catedras_visibles(request.user), pk=pk)
    cursadas = Cursada.objects.filter(catedra=catedra).order_by(
        Case(
            When(desactivada_en__isnull=True, then=Value(0)),
            default=Value(1),
            output_field=IntegerField(),
        ),
        "-pk",
    )
    query = request.GET.copy()
    query.pop("pagina", None)
    pagina = Paginator(cursadas, 5).get_page(request.GET.get("pagina"))
    return render(request, "academico/materia_detalle.html", {
        "catedra": catedra,
        "estructura": _estructura_materia(
            catedra, pagina,
        ),
        "pagina": pagina,
        "consulta": query.urlencode(),
        "alumnos_activos": Inscripcion.objects.filter(
            cursada__catedra=catedra, fecha_baja__isnull=True,
        ).count(),
    })


# Campo "padre" que ya está definido por el contexto de la cátedra.
CAMPO_PADRE = {
    "cursadas": ("catedra", Catedra),
    "comisiones": ("cursada", Cursada),
    "unidades": ("cursada", Cursada),
    "actividades": ("unidad", Unidad),
    "turnos": ("actividad", Actividad),
}


def _ancla(obj):
    """Identificador de la sección del detalle donde está el objeto."""
    if isinstance(obj, Turno):
        return f"actividad-{obj.actividad_id}"
    if isinstance(obj, Actividad):
        return f"actividad-{obj.pk}"
    if isinstance(obj, Unidad):
        return f"unidad-{obj.pk}"
    if isinstance(obj, (Comision, Cursada)):
        return f"cursada-{obj.pk if isinstance(obj, Cursada) else obj.cursada_id}"
    return ""


def _volver(catedra, ancla=""):
    url = reverse("SCT:materia_detalle", args=[catedra.pk])
    return f"{url}#{ancla}" if ancla else url


def _padre_del_contexto(request, recurso, catedra, instancia):
    """Devuelve el objeto padre fijado por el contexto, o None si hay que elegirlo."""
    campo, modelo = CAMPO_PADRE[recurso]
    if recurso == "cursadas":
        return catedra
    if instancia is not None and instancia.pk:
        return getattr(instancia, campo)
    if modelo == Cursada:
        candidatos = modelo.objects.filter(catedra=catedra)
    elif modelo == Unidad:
        candidatos = modelo.objects.filter(cursada__catedra=catedra)
    elif modelo == Actividad:
        candidatos = modelo.objects.filter(unidad__cursada__catedra=catedra)
    else:
        candidatos = modelo.objects.all()
    filtro_activa = FILTROS_CURSADA_ACTIVA.get(modelo)
    if filtro_activa:
        candidatos = candidatos.filter(**filtro_activa)
    cursada_id = request.GET.get("cursada")
    if cursada_id and cursada_id.isdigit():
        cursada = Cursada.objects.filter(
            pk=int(cursada_id), catedra=catedra,
        ).first()
        if cursada:
            if modelo == Cursada:
                candidatos = candidatos.filter(pk=cursada.pk)
            elif modelo == Unidad:
                candidatos = candidatos.filter(cursada=cursada)
            elif modelo == Actividad:
                candidatos = candidatos.filter(unidad__cursada=cursada)
    pedido = request.GET.get(campo)
    if pedido and pedido.isdigit():
        elegido = candidatos.filter(pk=int(pedido)).first()
        if elegido:
            return elegido
    if recurso in ("comisiones", "unidades", "actividades", "turnos") and candidatos.count() == 1:
        return candidatos.first()
    return None


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def materia_recurso(request, pk, recurso, obj_pk=None, recuperacion=False):
    if recurso not in RECURSOS_MATERIA:
        raise Http404
    exigir_gestion(request.user, recurso)
    catedra = get_object_or_404(catedras_visibles(request.user), pk=pk)
    volver_turnos = (
        recurso in ("unidades", "actividades", "turnos")
        and (request.GET.get("desde") == "turnos" or request.POST.get("desde") == "turnos")
    )
    volver_listado = (
        recurso == "turnos"
        and (request.GET.get("volver") == "listado" or request.POST.get("volver") == "listado")
    )
    instancia = None
    if obj_pk is not None:
        instancia = get_object_or_404(
            MODELOS[recurso], pk=obj_pk, **{FILTRO_MATERIA[recurso]: catedra},
        )
    singular, etiqueta_recurso = RECURSOS_MATERIA[recurso]
    if recurso == "turnos":
        if instancia is None:
            instancia = Turno(es_recuperacion=recuperacion)
        if instancia.es_recuperacion:
            singular = "turno de recuperación"
            etiqueta_recurso = "Turno de recuperación"
    motivo_bloqueo = (
        motivo_no_editar_turno(instancia)
        if recurso == "turnos" and instancia is not None and instancia.pk
        else None
    )
    estado_accion = request.POST.get("accion_estado") if request.method == "POST" else None
    motivo_estado_valor = request.POST.get("motivo_estado", "") if request.method == "POST" else ""
    estado_accion_error = None
    if (
        recurso == "turnos" and instancia is not None and instancia.pk
        and estado_accion in ("suspendido", "rehabilitar")
    ):
        if estado_accion == "rehabilitar":
            instancia.estado = EstadoCronograma.HABILITADO
            instancia.save(update_fields=["estado"])
            messages.success(request, "El turno fue rehabilitado.")
            if volver_listado:
                return redirect("SCT:docente_turnos")
            return redirect(_volver(catedra, _ancla(instancia)))
        motivo = motivo_estado_valor.strip()
        if not motivo:
            estado_accion_error = "Indicá el motivo del cambio de estado."
        else:
            try:
                resultado_estado = adm.suspender_turno_y_cancelar_sct(
                    request.user, instancia.pk, estado_accion, motivo,
                )
            except ValidationError as exc:
                estado_accion_error = " ".join(exc.messages)
            else:
                messages.success(
                    request,
                    f"Estado del turno actualizado. Cambios cancelados: "
                    f"{resultado_estado['cancelados']}.",
                )
                if resultado_estado["pendientes"]:
                    messages.warning(
                        request,
                        f"{resultado_estado['pendientes']} estudiante(s) quedaron "
                        "pendientes de reubicación.",
                    )
                if volver_turnos:
                    return redirect(f"{reverse('SCT:docente_turnos_crear')}?catedra={catedra.pk}")
                if volver_listado:
                    return redirect("SCT:docente_turnos")
                return redirect(_volver(catedra, _ancla(instancia)))
    datos_form = (
        request.POST
        if request.method == "POST" and estado_accion is None
        else None
    )
    form = formulario(recurso)(
        datos_form, instance=instancia, user=request.user, catedra=catedra,
    )
    for (rec, campo), ruta in RESTRICCION_CAMPOS.items():
        if rec == recurso and campo in form.fields:
            valor = catedra.pk if ruta == "pk" else catedra
            form.fields[campo].queryset = form.fields[campo].queryset.filter(**{ruta: valor})
    # El padre ya está definido por la cátedra donde se trabaja: no se vuelve a elegir.
    campo_padre, _ = CAMPO_PADRE[recurso]
    padre = _padre_del_contexto(request, recurso, catedra, instancia)
    contexto = [catedra.nombre]
    if padre is not None and campo_padre in form.fields:
        campo = form.fields[campo_padre]
        form.initial[campo_padre] = padre.pk
        campo.initial = padre.pk
        campo.disabled = True
        campo.widget = forms.HiddenInput()
        if recurso != "cursadas":
            contexto.append(
                f"Cursada {padre.periodo}" if isinstance(padre, Cursada)
                else f"Unidad {padre.numero}" if isinstance(padre, Unidad)
                else f"{padre.nombre} · Unidad {padre.unidad.numero}"
            )
    if recurso == "turnos" and padre is not None and "comisiones" in form.fields:
        form.fields["comisiones"].queryset = form.fields["comisiones"].queryset.filter(
            cursada=padre.unidad.cursada,
        )
    ancla_padre = _ancla(padre) if padre is not None and recurso != "cursadas" else ""
    if request.method == "POST" and estado_accion is None and form.is_valid():
        try:
            objeto = guardar(request.user, recurso, form)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            if recurso == "turnos" and obj_pk is not None:
                messages.success(request, "Turno actualizado correctamente.")
            elif recurso == "turnos":
                messages.success(request, "Turno creado correctamente.")
            else:
                messages.success(request, f"{etiqueta_recurso} guardada correctamente.")
            if volver_turnos:
                return redirect(f"{reverse('SCT:docente_turnos_crear')}?catedra={catedra.pk}")
            if volver_listado:
                return redirect("SCT:docente_turnos")
            return redirect(_volver(catedra, _ancla(objeto)))
    titulo = (
        f"{'Editar' if instancia and instancia.pk else 'Nuevo'} {singular}"
        if recurso == "turnos"
        else f"{'Editar' if instancia else 'Nuevo/a'} {singular}"
    )
    url_tipo_actividad = None
    if recurso == "actividades" and (instancia is None or instancia.pk is None):
        url_tipo_actividad = (
            f"{reverse('SCT:docente_tipo_actividad_nuevo')}?catedra={catedra.pk}"
        )
    edicion_turno = recurso == "turnos" and instancia is not None and instancia.pk is not None
    return render(request, "academico/materia_form.html", {
        "titulo": titulo,
        "subtitulo": " · ".join(contexto),
        "formulario": form,
        "editando": instancia is not None and instancia.pk is not None,
        "volver_turnos": volver_turnos,
        "volver_listado": volver_listado,
        "motivo_bloqueo": motivo_bloqueo,
        "es_turno": recurso == "turnos",
        "edicion_turno": edicion_turno,
        "estado_turno": instancia.estado_visible if edicion_turno else None,
        "estado_accion_error": estado_accion_error,
        "motivo_estado_valor": motivo_estado_valor,
        "actividad_turno": instancia.actividad.nombre if edicion_turno else None,
        "dia_turno": timezone.localtime(instancia.inicio).date() if edicion_turno else None,
        "url_tipo_actividad": url_tipo_actividad,
        "motivo_no_eliminar_turno": (
            motivo_no_eliminar_turno(instancia) if edicion_turno else None
        ),
        "url_eliminar_turno": (
            reverse("SCT:materia_turno_eliminar", args=[catedra.pk, instancia.pk])
            if edicion_turno and not motivo_no_eliminar_turno(instancia)
            else None
        ),
        "url_cancelar": (
            f"{reverse('SCT:docente_turnos_crear')}?catedra={catedra.pk}" if volver_turnos
            else reverse("SCT:docente_turnos") if volver_listado
            else _volver(
                catedra,
                _ancla(instancia) if instancia is not None and instancia.pk else ancla_padre,
            )
        ),
    })


@restringida()
@never_cache
@require_http_methods(["GET", "POST"])
def tipo_actividad_nuevo(request):
    exigir_gestion(request.user, "tipos")
    catedra_id = request.GET.get("catedra") or request.POST.get("catedra")
    catedra = catedras_visibles(request.user).filter(pk=catedra_id).first() if catedra_id else None
    if not es_admin(request.user) and catedra is None:
        raise PermissionDenied("Seleccioná una cátedra asignada para crear el tipo de actividad.")
    formulario_tipo = formulario("tipos")(request.POST or None, user=request.user)
    url_volver = reverse("SCT:docente_turnos_crear")
    if catedra:
        url_volver = f"{url_volver}?catedra={catedra.pk}"
    if request.method == "POST" and formulario_tipo.is_valid():
        try:
            guardar(request.user, "tipos", formulario_tipo)
        except ValidationError as exc:
            formulario_tipo.add_error(None, exc)
        else:
            messages.success(request, "Tipo de actividad creado correctamente.")
            return redirect(url_volver)
    return render(request, "academico/materia_form.html", {
        "titulo": "Nuevo tipo de actividad",
        "subtitulo": "Catálogo compartido de tipos de actividad.",
        "formulario": formulario_tipo,
        "editando": False,
        "volver_turnos": True,
        "catedra": catedra,
        "url_cancelar": url_volver,
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def materia_actividad_eliminar(request, pk, obj_pk):
    exigir_gestion(request.user, "actividades")
    catedra = get_object_or_404(catedras_visibles(request.user), pk=pk)
    actividad = get_object_or_404(
        Actividad, pk=obj_pk, unidad__cursada__catedra=catedra,
    )
    error = None
    if request.method == "POST":
        try:
            eliminar_actividad(request.user, actividad.pk)
        except ValidationError as exc:
            error = exc.messages[0]
        else:
            messages.success(request, f"Actividad «{actividad.nombre}» eliminada del cronograma.")
            return redirect(_volver(catedra, f"unidad-{actividad.unidad_id}"))
    return render(request, "academico/actividad_eliminar.html", {
        "catedra": catedra,
        "actividad": actividad,
        "turnos": Turno.objects.filter(actividad=actividad).count(),
        "url_volver": _volver(catedra, f"actividad-{actividad.pk}"),
        "error": error,
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def materia_turno_eliminar(request, pk, obj_pk):
    exigir_gestion(request.user, "turnos")
    catedra = get_object_or_404(catedras_visibles(request.user), pk=pk)
    turno = get_object_or_404(
        Turno.objects.select_related(
            "actividad__tipo", "actividad__unidad__cursada__catedra",
        ),
        pk=obj_pk, actividad__unidad__cursada__catedra=catedra,
    )
    motivo_bloqueo = motivo_no_eliminar_turno(turno)
    error = None
    if request.method == "POST":
        try:
            eliminar_turno(request.user, turno.pk)
        except ValidationError as exc:
            error = exc.messages[0]
        else:
            messages.success(
                request, f"Turno de «{turno.actividad.nombre}» eliminado del cronograma.",
            )
            return redirect("SCT:docente_turnos")
    return render(request, "academico/turno_eliminar.html", {
        "catedra": catedra,
        "turno": turno,
        "numeros": sorted(turno.comisiones.values_list("numero", flat=True)),
        "url_volver": reverse("SCT:docente_turnos"),
        "motivo_bloqueo": motivo_bloqueo,
        "error": error,
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def materia_cursada_desactivar(request, pk, obj_pk):
    exigir_gestion(request.user, "cursadas")
    catedra = get_object_or_404(catedras_visibles(request.user), pk=pk)
    cursada = get_object_or_404(Cursada, pk=obj_pk, catedra=catedra)
    cierre_pasado = cursada.cierre_pasado()
    necesita_segunda = False
    error = None
    if request.method == "POST":
        if cursada.desactivada_en is not None:
            error = "Esta cursada ya está desactivada."
        elif not cierre_pasado and request.POST.get("confirmacion_anticipada") != "1":
            necesita_segunda = True
        else:
            try:
                desactivar_cursada(request.user, cursada.pk)
            except ValidationError as exc:
                error = exc.messages[0]
            else:
                messages.success(
                    request,
                    f"Cursada «{cursada.periodo}» desactivada. Ya no aparecerá en los listados operativos.",
                )
                return redirect(_volver(catedra, f"cursada-{cursada.pk}"))
    return render(request, "academico/cursada_desactivar.html", {
        "catedra": catedra,
        "cursada": cursada,
        "cierre_pasado": cierre_pasado,
        "necesita_segunda": necesita_segunda,
        "url_volver": _volver(catedra, f"cursada-{cursada.pk}"),
        "error": error,
    })
