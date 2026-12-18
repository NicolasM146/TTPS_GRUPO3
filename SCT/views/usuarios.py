"""Pantallas de acceso y gestión; las reglas permanecen en servicios."""
from functools import wraps

from django import forms
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from SCT.forms.usuarios import (
    AccesoForm, BajaInscripcionForm, CuentaForm, FiltrosPadronForm, ImportacionForm, MotivoForm,
    PasswordForm, RecuperacionForm, RegistroForm,
)
from SCT.models import Comision, Inscripcion, MembresiaDocente, PerfilUsuario
from SCT.services import autenticacion as auth, padron as pad, usuarios as cuentas
from SCT.services.academico import perfil

MENSAJE_CORREO = "Si los datos corresponden a una cuenta habilitada para este trámite, recibirás un correo con los pasos a seguir."
MENSAJE_CORREO_FALLIDO = (
    "La cuenta fue creada, pero no se pudo enviar el correo de activación. "
    "Verificá que la dirección sea correcta e intentá reenviar la activación."
)


def restringida(admin=False):
    def decorar(vista):
        @wraps(vista)
        @login_required
        @never_cache
        def ejecutar(request, *args, **kwargs):
            (cuentas.exigir_admin if admin else pad.exigir_padron)(request.user)
            return vista(request, *args, **kwargs)
        return ejecutar
    return decorar


def destino(user):
    rol = perfil(user).rol
    if rol == PerfilUsuario.Rol.ALUMNO:
        return "SCT:cronograma"
    if rol == PerfilUsuario.Rol.ADMIN:
        return "SCT:usuarios"
    return "SCT:docente_turnos"


def pantalla_form(request, titulo, formulario, **contexto):
    return render(request, "usuarios/formulario.html", {
        "titulo": titulo, "formulario": formulario, **contexto,
    })


@never_cache
@require_http_methods(["GET", "POST"])
def ingresar(request):
    if request.user.is_authenticated:
        return redirect(destino(request.user))
    form = AccesoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        u = None
        if auth.login_permitido(datos["identificador"]):
            u = authenticate(request, username=datos["identificador"], password=datos["password"])
        if u:
            auth.reiniciar_intentos_login(datos["identificador"])
            login(request, u)
            return redirect(destino(u))
        if not auth.login_permitido(datos["identificador"]):
            form.add_error(
                None,
                "Tu cuenta fue bloqueada por acumular 5 intentos fallidos de inicio de sesión. "
                "Intentá nuevamente en 15 minutos.",
            )
            return pantalla_form(request, "Iniciar sesión", form, acceso=True)
        if auth.registrar_fallo_login(datos["identificador"]):
            form.add_error(
                None,
                "Tu cuenta fue bloqueada por alcanzar el límite de 5 intentos fallidos de inicio de sesión. "
                "Intentá nuevamente en 15 minutos.",
            )
            return pantalla_form(request, "Iniciar sesión", form, acceso=True)
        form.add_error(None, "No se pudo iniciar sesión. Revisá tus credenciales o intentá nuevamente más tarde.")
    return pantalla_form(request, "Iniciar sesión", form, acceso=True)


@login_required
@require_POST
def salir(request):
    logout(request)
    return redirect("SCT:inicio")


@never_cache
@require_http_methods(["GET", "POST"])
def registro(request):
    form = RegistroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if auth.permitir_peticion(request, "registro", form.cleaned_data["legajo"]):
            if not PerfilUsuario.objects.filter(rol=PerfilUsuario.Rol.ALUMNO, legajo=form.cleaned_data["legajo"]).exists():
                form.add_error("legajo", "El legajo no figura en el padrón.")
                return pantalla_form(request, "Primer ingreso", form)
            try:
                correo_pendiente = auth.solicitar_registro(
                    form.cleaned_data["legajo"], form.cleaned_data["password"], request.build_absolute_uri("/"),
                    enviar=False,
                )
                if correo_pendiente:
                    auth.enviar_token(correo_pendiente)
            except (ValidationError, auth.EmailDeliveryError):
                # Los detalles dependientes de una identidad no se revelan al visitante.
                pass
        messages.success(request, MENSAJE_CORREO)
        return redirect("SCT:inicio")
    return pantalla_form(request, "Primer ingreso", form)


@never_cache
@require_http_methods(["GET", "POST"])
def recuperar(request):
    form = RecuperacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if auth.permitir_peticion(request, "recuperar", form.cleaned_data["identificador"]):
            correo_pendiente = auth.solicitar_recuperacion(
                form.cleaned_data["identificador"], request.build_absolute_uri("/"), enviar=False,
            )
            if correo_pendiente:
                try:
                    auth.enviar_token(correo_pendiente)
                except auth.EmailDeliveryError:
                    pass
        messages.success(request, MENSAJE_CORREO)
        return redirect("SCT:inicio")
    return pantalla_form(request, "Recuperar contraseña", form)


@never_cache
@require_http_methods(["GET", "POST"])
def confirmar_enlace(request, secreto):
    token = auth.buscar_token(secreto)
    if token is None:
        return render(request, "usuarios/aviso.html", {"titulo": "Enlace no disponible", "texto": "El enlace venció o ya fue utilizado. Solicitá uno nuevo."}, status=400)
    necesita_clave = token.finalidad == "recuperacion" or not token.perfil.usuario.has_usable_password()
    form = PasswordForm(request.POST or None) if necesita_clave else None
    error = None
    if request.method == "POST" and (not necesita_clave or form.is_valid()):
        try:
            auth.consumir_token(secreto, form.cleaned_data["password"] if form else None)
        except ValidationError as exc:
            if form:
                form.add_error(None, exc)
            else:
                error = " ".join(exc.messages)
        else:
            messages.success(request, "Tu cuenta está lista. Iniciá sesión con tu contraseña.")
            return redirect("SCT:inicio")
    return pantalla_form(request, "Definir contraseña" if necesita_clave else "Confirmar cuenta", form, error=error, confirmar=True)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def cambiar_password(request):
    perfil(request.user)
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Contraseña actualizada.")
        return redirect(destino(user))
    return pantalla_form(request, "Cambiar contraseña", form)


@restringida()
@require_safe
def padron(request):
    form = FiltrosPadronForm(request.GET, actor=request.user)
    valido = form.is_valid()
    sin_catedras = False
    inscripciones = Inscripcion.objects.none()
    if valido:
        filtros = dict(form.cleaned_data)
        if "catedras" in request.GET:
            # El usuario ya usó el filtro: se respeta lo marcado; si no marcó ninguna, no hay resultados.
            sin_catedras = not filtros["catedras"]
        else:
            # Primera visita: todas las cátedras visibles para el usuario.
            filtros["catedras"] = form.fields["catedras"].queryset
        if not sin_catedras:
            inscripciones = pad.consultar_padron(request.user, filtros)
    alumnos = {}
    for inscripcion in inscripciones:
        alumno = alumnos.setdefault(inscripcion.alumno_id, {
            "id": inscripcion.alumno_id,
            "nombre": f"{inscripcion.alumno.usuario.last_name}, {inscripcion.alumno.usuario.first_name}",
            "legajo": inscripcion.alumno.legajo,
            "correo": inscripcion.alumno.correo,
            "catedras": set(),
            "inscripciones": [],
            "bajas": [],
        })
        alumno["inscripciones"].append(
            f"{inscripcion.cursada.catedra.nombre}: {inscripcion.fecha_alta:%d/%m/%Y}"
            + (f" · Baja {inscripcion.fecha_baja:%d/%m/%Y}" if inscripcion.fecha_baja else " · Vigente")
        )
        if not inscripcion.fecha_baja:
            alumno["catedras"].add(inscripcion.cursada.catedra.nombre)
            alumno["bajas"].append(inscripcion.pk)
    query = request.GET.copy()
    query.pop("pagina", None)
    pagina = Paginator(list(alumnos.values()), 12).get_page(request.GET.get("pagina"))
    from django.urls import reverse
    es_admin = perfil(request.user).rol == "administrador"
    for alumno in pagina:
        alumno["editar"] = reverse("SCT:editar_usuario", args=[alumno["id"]]) if es_admin else None
        alumno["baja"] = reverse("SCT:baja_inscripcion", args=[alumno["bajas"][0]]) if es_admin and alumno["bajas"] else None
    filas_react = [{
        "id": alumno["id"], "nombre": alumno["nombre"], "legajo": alumno["legajo"],
        "correo": alumno["correo"], "catedras": sorted(alumno["catedras"]),
        "editar": alumno["editar"], "baja": alumno["baja"],
        "movimientos": reverse("SCT:movimientos_alumno", args=[alumno["id"]]) if es_admin else None,
    } for alumno in pagina]
    return render(request, "usuarios/padron.html", {
        "formulario": form, "pagina": pagina, "consulta": query.urlencode(),
        "sin_catedras": sin_catedras,
        "tabla_react": {"tipo": "padron", "filas": filas_react, "admin": es_admin,
                        "total": pagina.paginator.count},
    })


@restringida()
@require_http_methods(["GET", "POST"])
def importar(request):
    form = ImportacionForm(request.POST or None, request.FILES or None, actor=request.user)
    resultado = None
    if request.method == "POST" and form.is_valid():
        try:
            resultado = pad.importar_padron(request.user, form.cleaned_data["cursada"].pk, form.cleaned_data["archivo"])
        except ValidationError as exc:
            form.add_error(None, exc)
    return pantalla_form(request, "Importar padrón", form, resultado=resultado, archivo=True)


@restringida(admin=True)
@require_safe
def usuarios(request):
    filas = PerfilUsuario.objects.filter(
        eliminado_en__isnull=True,
    ).exclude(rol=PerfilUsuario.Rol.ALUMNO).select_related("usuario").order_by("usuario__last_name", "pk")
    busqueda = request.GET.get("buscar", "").strip()[:200]
    rol = request.GET.get("rol", "")
    if rol in (PerfilUsuario.Rol.DOCENTE, PerfilUsuario.Rol.ADMIN):
        filas = filas.filter(rol=rol)
    else:
        rol = ""
    for palabra in busqueda.split():
        filas = filas.filter(
            Q(usuario__first_name__icontains=palabra)
            | Q(usuario__last_name__icontains=palabra)
            | Q(legajo__icontains=palabra)
            | Q(correo__icontains=palabra)
        )
    pagina = Paginator(filas, 12).get_page(request.GET.get("pagina"))
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    from django.urls import reverse
    from django.middleware.csrf import get_token
    datos = [{"id": p.pk, "nombre": f"{p.usuario.first_name} {p.usuario.last_name}",
              "correo": p.correo, "legajo": p.legajo, "rol": p.get_rol_display(),
              "rol_codigo": p.rol,
              "estado": "Eliminada" if p.eliminado_en else "Desactivada" if p.desactivado_en else "Activa" if p.usuario.is_active else "Pendiente de activación",
              "estado_codigo": "eliminada" if p.eliminado_en else "desactivada" if p.desactivado_en else "activa" if p.usuario.is_active else "pendiente",
              "editar": reverse("SCT:editar_usuario", args=[p.pk]),
              "desactivar": reverse("SCT:desactivar_usuario", args=[p.pk]) if not p.desactivado_en and not p.eliminado_en else None,
              "reactivar": reverse("SCT:reactivar_usuario", args=[p.pk]) if p.desactivado_en and not p.eliminado_en else None,
              "eliminar": reverse("SCT:eliminar_usuario", args=[p.pk]) if not p.desactivado_en and not p.eliminado_en else None,
              "invitar": reverse("SCT:invitar_usuario", args=[p.pk]) if not p.desactivado_en and not p.email_confirmado_en and not p.usuario.is_active else None}
             for p in pagina]
    return render(request, "usuarios/lista.html", {"pagina": pagina, "busqueda": busqueda, "rol": rol, "consulta": consulta.urlencode(), "tabla_react": {
        "tipo": "usuarios", "filas": datos, "total": pagina.paginator.count, "csrf": get_token(request)}})


@restringida()
@require_http_methods(["GET", "POST"])
def cuenta(request, pk=None, crear_alumno=False):
    es_admin = perfil(request.user).rol == PerfilUsuario.Rol.ADMIN
    if not es_admin and (pk is not None or not crear_alumno):
        raise PermissionDenied
    p = get_object_or_404(PerfilUsuario.objects.select_related("usuario"), pk=pk) if pk else None
    inicial = cuentas.datos_publicables(p) if p else {}
    if p:
        inicial["comisiones"] = p.inscripcion_set.filter(fecha_baja__isnull=True).values_list("comision_id", flat=True)
        inicial["catedras"] = MembresiaDocente.objects.filter(docente=p).values_list("catedra_id", flat=True)
    form = CuentaForm(request.POST or None, initial=inicial, actor=request.user)
    if p:
        form.fields["comisiones"].queryset = Comision.objects.filter(
            Q(cursada__desactivada_en__isnull=True) | Q(pk__in=inicial["comisiones"]),
        ).select_related("cursada__catedra")
    if not p or p.rol != PerfilUsuario.Rol.ALUMNO:
        form.fields.pop("motivo_baja", None)
    if crear_alumno:
        form.fields['rol'].choices = [(PerfilUsuario.Rol.ALUMNO, 'Alumno')]
        form.fields['rol'].initial = PerfilUsuario.Rol.ALUMNO
        form.fields['rol'].disabled = True
        form.fields['rol'].widget = forms.HiddenInput()
    elif not p:
        form.fields['rol'].choices = [('', 'Seleccionar una opción'), (PerfilUsuario.Rol.DOCENTE, 'Docente'), (PerfilUsuario.Rol.ADMIN, 'Administrador')]
    enlace_activacion_manual = None
    if request.method == "POST" and form.is_valid():
        correo_pendiente = None
        try:
            with transaction.atomic():
                guardado = cuentas.guardar_cuenta(request.user, form.cleaned_data, pk)
                if p is None:
                    correo_pendiente = auth.invitar_cuenta(
                        request.user, guardado, request.build_absolute_uri("/"), enviar=False,
                    )
            if correo_pendiente:
                auth.enviar_token(correo_pendiente)
        except ValidationError as exc:
            form.add_error(None, exc)
        except auth.EmailDeliveryError:
            if correo_pendiente:
                enlace_activacion_manual = correo_pendiente[1]
            form.add_error(None, MENSAJE_CORREO_FALLIDO)
        except IntegrityError:
            form.add_error(None, "Los datos coinciden con otra cuenta existente.")
        else:
            messages.success(request, "Cuenta guardada." + (" Se envió el enlace de activación." if p is None else ""))
            return redirect("SCT:padron" if crear_alumno or (p and p.rol == PerfilUsuario.Rol.ALUMNO) else "SCT:usuarios")
    es_alumno = crear_alumno or (p and p.rol == PerfilUsuario.Rol.ALUMNO)
    return pantalla_form(
        request,
        "Editar alumno" if es_alumno and p else "Crear alumno" if crear_alumno else "Editar usuario" if p else "Crear usuario",
        form,
        formulario_cuenta=True,
        editando_cuenta=bool(p),
        crear_alumno=crear_alumno,
        cancelar_cuenta=reverse('SCT:padron' if es_alumno else 'SCT:usuarios'),
        url_activacion_manual=enlace_activacion_manual,
    )


@restringida(admin=True)
@require_http_methods(["GET", "POST"])
def desactivar(request, pk):
    p = get_object_or_404(PerfilUsuario.objects.select_related("usuario"), pk=pk)
    form = MotivoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            cuentas.desactivar_cuenta(request.user, pk, form.cleaned_data["motivo"])
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Cuenta desactivada. Se conserva su historial.")
            return redirect("SCT:usuarios")
    return pantalla_form(
        request, "Desactivar cuenta", form,
        alumno_nombre=f"{p.usuario.first_name} {p.usuario.last_name}".strip(),
        url_volver=reverse("SCT:usuarios"),
        boton_confirmacion="Desactivar",
    )


@restringida(admin=True)
@require_POST
def reactivar(request, pk):
    get_object_or_404(PerfilUsuario, pk=pk)
    try:
        cuentas.reactivar_cuenta(request.user, pk)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, "Cuenta reactivada. Se conserva su historial.")
    return redirect("SCT:usuarios")


@restringida(admin=True)
@require_POST
def eliminar_logicamente(request, pk):
    p = get_object_or_404(PerfilUsuario, pk=pk)
    try:
        cuentas.eliminar_cuenta_logica(request.user, pk, request.POST.get("motivo", ""))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, "Usuario eliminado lógicamente. Se conserva su historial.")
    return redirect("SCT:usuarios")


@restringida(admin=True)
@require_http_methods(["GET", "POST"])
def baja(request, pk):
    i = get_object_or_404(Inscripcion.objects.select_related("alumno__usuario", "cursada__catedra"), pk=pk)
    inscripciones = Inscripcion.objects.filter(
        alumno=i.alumno, fecha_baja__isnull=True,
    ).select_related("cursada__catedra").order_by("cursada__catedra__nombre")
    form = BajaInscripcionForm(
        request.POST or None, inscripciones=inscripciones,
        initial={"catedra": str(i.pk)},
    )
    if request.method == "POST" and form.is_valid():
        seleccion = form.cleaned_data["catedra"]
        objetivos = inscripciones if seleccion == "todas" else inscripciones.filter(pk=int(seleccion))
        for inscripcion in objetivos:
            cuentas.baja_inscripcion(request.user, inscripcion.pk, form.cleaned_data["motivo"])
        messages.success(request, "Baja registrada. Se conserva el historial de inscripciones.")
        return redirect("SCT:padron")
    return pantalla_form(
        request, "Baja de inscripción", form,
        alumno_nombre=f"{i.alumno.usuario.first_name} {i.alumno.usuario.last_name}".strip(),
        alumno_legajo=i.alumno.legajo,
        url_volver=reverse("SCT:padron"),
        boton_confirmacion="Baja",
    )


@restringida(admin=True)
@require_POST
def reenviar_invitacion(request, pk):
    p = get_object_or_404(PerfilUsuario, pk=pk)
    try:
        if auth.permitir_peticion(request, "invitacion", str(pk)):
            correo_pendiente = auth.invitar_cuenta(
                request.user, p, request.build_absolute_uri("/"), enviar=False,
            )
            auth.enviar_token(correo_pendiente)
            messages.success(request, "Se envió un nuevo enlace de activación.")
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    except auth.EmailDeliveryError:
        messages.error(request, MENSAJE_CORREO_FALLIDO)
    return redirect("SCT:usuarios")
