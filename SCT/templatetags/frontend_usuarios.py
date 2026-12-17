"""Datos de formularios Django para los componentes React."""
from django import forms, template
from django.middleware.csrf import get_token

register = template.Library()


@register.simple_tag(takes_context=True)
def datos_formulario(
    context, formulario, boton, metodo='post', archivo=False, confirmar=False,
    cuenta=False, peligro=False,
):
    campos = []
    if formulario is not None:
        for campo in formulario:
            widget = campo.field.widget
            tipo = 'select' if isinstance(widget, forms.Select) else 'textarea' if isinstance(widget, forms.Textarea) else (getattr(widget, 'input_type', None) or 'text')
            valor = campo.value()
            multiple = isinstance(widget, forms.SelectMultiple)
            if multiple:
                valor = [str(v) for v in (valor or [])]
            elif tipo in ('password', 'file'):
                valor = ''
            else:
                valor = str(valor) if valor is not None else ''
            opciones = []
            if isinstance(widget, forms.Select):
                comisiones = {}
                if campo.name == 'comisiones' and isinstance(campo.field, forms.ModelMultipleChoiceField):
                    comisiones = {str(c.pk): f'{c.cursada.catedra.nombre} · {c.cursada.periodo}' for c in campo.field.queryset}
                for grupo, opciones_grupo, _ in widget.optgroups(campo.html_name, valor):
                    for opcion in opciones_grupo:
                        opciones.append({'valor': str(opcion['value']), 'etiqueta': str(opcion['label']), 'grupo': comisiones.get(str(opcion['value']), '')})
            ayuda = str(campo.help_text) if campo.help_text else ''
            errores = [str(error) for error in campo.errors]
            descripciones = []
            if ayuda:
                descripciones.append(f'{campo.auto_id}_helptext')
            if errores:
                descripciones.append(f'{campo.auto_id}_error')
            campos.append({
                'nombre': campo.html_name, 'id': campo.auto_id, 'etiqueta': str(campo.label),
                'tipo': tipo, 'valor': valor, 'multiple': multiple, 'opciones': opciones,
                'requerido': campo.field.required, 'max_length': getattr(campo.field, 'max_length', None),
                'autocomplete': widget.attrs.get('autocomplete', ''), 'accept': widget.attrs.get('accept', ''),
                'min': widget.attrs.get('min', getattr(campo.field, 'min_value', None)) if tipo == 'number' else None,
                'step': widget.attrs.get('step') if tipo == 'number' else None,
                'ayuda': ayuda, 'errores': errores, 'descripcion': ' '.join(descripciones),
            })
    return {'campos': campos, 'metodo': metodo, 'csrf': get_token(context['request']) if metodo == 'post' else '',
            'boton': boton, 'archivo': archivo, 'confirmar': confirmar, 'cuenta': cuenta,
            'peligro': peligro,
            'editando_cuenta': bool(context.get('editando_cuenta')),
            'crear_alumno': bool(context.get('crear_alumno')),
            'errores': [str(e) for e in formulario.non_field_errors()] if formulario else []}
