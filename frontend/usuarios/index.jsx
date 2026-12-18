import React, { useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { FormControl, FormLabel, InputAdornment, OutlinedInput, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, ThemeProvider, createTheme } from '@mui/material';
import Pill from './components/Pill';

const tema = createTheme({
  palette: { primary: { main: '#006c64' } },
  typography: { fontFamily: 'system-ui, sans-serif' },
  shape: { borderRadius: 4 },
  components: {
    MuiOutlinedInput: {
      styleOverrides: {
        input: { border: 0, background: 'transparent', minHeight: 0, padding: '14px' },
        inputMultiline: { padding: 0 },
      },
    },
  },
});

function Errores({ errores, id }) {
  if (!errores.length) return null;
  return (
    <ul className="errorlist" id={id} role="alert">
      {errores.map((error, indice) => <li key={indice}>{error}</li>)}
    </ul>
  );
}

function Campo({ campo, onChange, cuenta, archivo, onArchivoChange }) {
  const [archivoNombre, setArchivoNombre] = useState('');
  const [arrastrando, setArrastrando] = useState(false);
  const [passwordVisible, setPasswordVisible] = useState(false);
  const archivoInput = useRef(null);
  const atributos = {
    id: campo.id,
    name: campo.nombre,
    required: campo.requerido,
    'aria-describedby': campo.descripcion || undefined,
    
  };
  let control;
  if (cuenta && campo.nombre === 'comisiones') {
    const grupos = campo.opciones.reduce((resultado, opcion) => {
      (resultado[opcion.grupo] ||= []).push(opcion);
      return resultado;
    }, {});
    control = (
      <div className="comisiones-por-catedra">
        {Object.entries(grupos).map(([nombre, opciones]) => (
          <details className="selector-multiple" key={nombre}>
            <summary>{nombre} · {opciones.filter(opcion => campo.valor.includes(opcion.valor)).length} seleccionadas</summary>
            <div className="selector-multiple__opciones">
              {opciones.map(opcion => (
                <label key={opcion.valor}>
                  <input type="checkbox" name={campo.nombre} value={opcion.valor} checked={campo.valor.includes(opcion.valor)} onChange={onChange} />
                  <span>{opcion.etiqueta.split(' · Comisión ').pop().replace(/^/, 'Comisión ')}</span>
                </label>
              ))}
            </div>
          </details>
        ))}
        {!campo.opciones.length && <p>No hay comisiones disponibles.</p>}
      </div>
    );
  } else if (cuenta && campo.multiple) {
    const seleccionadas = campo.opciones.filter(opcion => campo.valor.includes(opcion.valor));
    control = (
      <details className="selector-multiple">
        <summary id={campo.id} aria-label={campo.etiqueta} aria-describedby={campo.descripcion || undefined}>
          {seleccionadas.length ? `${seleccionadas.length} seleccionada${seleccionadas.length === 1 ? '' : 's'}` : 'Seleccionar opciones'}
        </summary>
        <div className="selector-multiple__opciones">
          {campo.opciones.length ? campo.opciones.map(opcion => (
            <label key={opcion.valor}>
              <input type="checkbox" name={campo.nombre} value={opcion.valor} checked={campo.valor.includes(opcion.valor)} onChange={onChange} />
              <span>{opcion.etiqueta}</span>
            </label>
          )) : <p>No hay opciones disponibles.</p>}
        </div>
      </details>
    );
  } else if (archivo && campo.nombre === 'cursada') {
    const opciones = campo.opciones.filter(opcion => opcion.valor);
    const seleccionada = opciones.find(opcion => opcion.valor === campo.valor);
    control = (
      <details className="selector-multiple selector-importacion">
        <summary id={campo.id} aria-label="Cursada" aria-describedby={campo.descripcion || undefined}>
          {seleccionada ? seleccionada.etiqueta : 'Seleccionar una opción'}
        </summary>
        <div className="selector-multiple__opciones">
          {opciones.length ? opciones.map(opcion => (
            <label key={opcion.valor}>
              <input type="radio" name={campo.nombre} value={opcion.valor} required={campo.requerido}
                     checked={campo.valor === opcion.valor} onChange={onChange}
                     onInvalid={evento => { evento.currentTarget.closest('details').open = true; }} />
              <span>{opcion.etiqueta}</span>
            </label>
          )) : <p>No hay cátedras disponibles.</p>}
        </div>
      </details>
    );
  } else if (campo.tipo === 'select') {
    control = (
      <select {...atributos} multiple={campo.multiple} value={campo.valor} onChange={onChange}>
        {campo.opciones.map((opcion, indice) => (
          <option key={indice} value={opcion.valor}>{opcion.etiqueta}</option>
        ))}
      </select>
    );
  } else if (campo.tipo === 'file') {
    control = (
      <div className={`selector-archivo${arrastrando ? ' selector-archivo--arrastrando' : ''}`}
           onDragOver={evento => { evento.preventDefault(); setArrastrando(true); }}
           onDragLeave={evento => { if (!evento.currentTarget.contains(evento.relatedTarget)) setArrastrando(false); }}
           onDrop={evento => {
             evento.preventDefault();
             setArrastrando(false);
             if (!evento.dataTransfer.files.length) return;
             archivoInput.current.files = evento.dataTransfer.files;
             const nombre = archivoInput.current.files[0]?.name || '';
             setArchivoNombre(nombre);
             onArchivoChange(Boolean(nombre));
           }}>
        <label className="boton boton--secundario" htmlFor={campo.id}>
          {archivoNombre || 'Seleccionar o arrastrar archivo'}
        </label>
        <input {...atributos} ref={archivoInput} className="selector-archivo__input" type="file"
               accept={campo.accept || undefined}
               onChange={evento => {
                 const nombre = evento.target.files[0]?.name || '';
                 setArchivoNombre(nombre);
                 onArchivoChange(Boolean(nombre));
               }} />
      </div>
    );
  } else if (campo.tipo === 'textarea') {
    control = <OutlinedInput {...atributos} multiline rows={3} fullWidth value={campo.valor} onChange={onChange} />;
  } else if (campo.tipo === 'password') {
    control = (
      <OutlinedInput
        {...atributos}
        fullWidth
        inputProps={{ maxLength: campo.max_length || undefined }}
        type={passwordVisible ? 'text' : 'password'}
        autoComplete={campo.autocomplete || undefined}
        value={campo.valor}
        onChange={onChange}
        endAdornment={
          <InputAdornment position="end">
            <button
              className="boton-visibilidad-clave"
              type="button"
              aria-label={passwordVisible ? `Ocultar ${campo.etiqueta.toLowerCase()}` : `Ver ${campo.etiqueta.toLowerCase()}`}
              aria-pressed={passwordVisible}
              onClick={() => setPasswordVisible(visible => !visible)}
            >
              {passwordVisible ? 'Ocultar' : 'Ver'}
            </button>
          </InputAdornment>
        }
      />
    );
  } else {
    control = (
      <OutlinedInput
        {...atributos}
        fullWidth
        inputProps={{
          maxLength: campo.max_length || undefined,
          accept: campo.accept || undefined,
          min: campo.min ?? undefined,
          step: campo.step ?? undefined,
        }}
        type={campo.tipo}
        autoComplete={campo.autocomplete || undefined}
        value={campo.tipo === 'file' || campo.tipo === 'password' ? undefined : campo.valor}
        onChange={campo.tipo === 'file' ? undefined : onChange}
      />
    );
  }
  return (
    <FormControl className={cuenta ? `campo-cuenta campo-cuenta--${campo.nombre}` : undefined} fullWidth sx={{ mb: 2.5 }} error={campo.errores.length > 0}>
      <FormLabel htmlFor={campo.id}>
        {campo.etiqueta}:
      </FormLabel>
      {control}
      {campo.ayuda && (
        <div
          className="mt-1.5 text-sm"
          id={`${campo.id}_helptext`}
          dangerouslySetInnerHTML={{ __html: campo.ayuda }}
        />
      )}
      <Errores errores={campo.errores} id={`${campo.id}_error`} />
    </FormControl>
  );
}

function Formulario({ datos, cancelar, volver }) {
  const [campos, setCampos] = useState(datos.campos);
  const [archivoSeleccionado, setArchivoSeleccionado] = useState(false);
  function actualizar(indice, evento) {
    const elemento = evento.target;
    const valor = elemento.type === 'checkbox'
      ? (elemento.checked ? [...campos[indice].valor, elemento.value] : campos[indice].valor.filter(valor => valor !== elemento.value))
      : elemento.multiple
      ? Array.from(elemento.selectedOptions, opcion => opcion.value)
      : elemento.value;
    setCampos(actuales => actuales.map((campo, i) => (
      i === indice ? { ...campo, valor } : campo
    )));
  }
  const rol = campos.find(campo => campo.nombre === 'rol')?.valor;
  const visible = campo => !datos.cuenta || (!['legajo', 'dni', 'comisiones', 'catedras'].includes(campo.nombre)
    || (rol === 'alumno' && ['legajo', 'dni', 'comisiones'].includes(campo.nombre))
    || (rol === 'docente' && campo.nombre === 'catedras'));
  return (
    <form className={datos.cuenta ? 'formulario-cuenta' : undefined} method={datos.metodo} encType={datos.archivo ? 'multipart/form-data' : undefined}>
      {datos.csrf && <input type="hidden" name="csrfmiddlewaretoken" value={datos.csrf} />}
      <Errores errores={datos.errores} />
      <div className={datos.cuenta ? 'formulario-cuenta__campos' : undefined}>
        {campos.map((campo, indice) => visible(campo) && !(datos.crear_alumno && campo.nombre === 'rol') && (
          <Campo key={campo.nombre} campo={campo} cuenta={datos.cuenta} archivo={datos.archivo} onArchivoChange={setArchivoSeleccionado} onChange={evento => actualizar(indice, evento)} />
        ))}
      </div>
      {datos.confirmar && campos.length === 0 && (
        <p>Confirmá tu cuenta para habilitar el acceso al sistema.</p>
      )}
      <div className="formulario-acciones">
        {volver && <a className="boton boton--primario" href={volver}>Volver</a>}
        {datos.cuenta && <a className="boton boton--peligro-solid" href={cancelar}>Cancelar</a>}
        <button className={`boton ${datos.peligro ? 'boton--peligro-solid' : 'boton--primario'}`} type="submit" disabled={datos.archivo && !archivoSeleccionado}>{datos.boton}</button>
      </div>
    </form>
  );
}

function FilaPadron({ fila, admin }) {
  return (
    <TableRow>
      <TableCell className="identidad-padron">{fila.nombre}</TableCell>
      <TableCell className="identidad-padron">{fila.legajo}</TableCell>
      <TableCell>{fila.correo}</TableCell>
      <TableCell>
        <div className="lista-catedras-padron">
          {fila.catedras.map(catedra => <span className="etiqueta-catedra-padron" key={catedra}>{catedra}</span>)}
        </div>
      </TableCell>
      {admin && (
        <TableCell>
          {fila.editar && <a className="boton boton--secundario" href={fila.editar}>Editar</a>}
          {fila.movimientos && (
            <a className="boton boton--secundario" href={fila.movimientos} aria-label={`Ver movimientos de ${fila.nombre}`}>Movimientos</a>
          )}
          {fila.baja && <a className="boton boton--peligro" href={fila.baja}>Baja</a>}
        </TableCell>
      )}
    </TableRow>
  );
}

function FilaUsuario({ fila, csrf }) {
  return (
    <TableRow>
      <TableCell>{fila.nombre}</TableCell>
      <TableCell>{fila.correo}{fila.legajo && <><br />{fila.legajo}</>}</TableCell>
      <TableCell><Pill tone={`rol-${fila.rol_codigo}`}>{fila.rol}</Pill></TableCell>
      <TableCell><Pill tone={`estado-${fila.estado_codigo}`}>{fila.estado}</Pill></TableCell>
      <TableCell align="right" className="acciones-usuario">
        <a className="boton boton--secundario" href={fila.editar}>Editar</a>
        {fila.desactivar && <>
          <button className="boton boton--peligro usuario-accion-estado" type="button" data-confirmar-modal={`opciones-usuario-${fila.id}`}>Desactivar/eliminar</button>
          <dialog id={`opciones-usuario-${fila.id}`} className="modal-confirmacion modal-confirmacion--opciones"><h2>¿Qué acción querés realizar?</h2><p>Elegí cómo querés cambiar el estado de la cuenta de {fila.nombre}.</p><div className="modal-confirmacion__acciones modal-confirmacion__acciones--vertical"><button className="boton boton--peligro" type="button" data-confirmar-modal={`confirmar-desactivacion-${fila.id}`}>Desactivar cuenta</button><button className="boton boton--peligro-solid" type="button" data-confirmar-modal={`confirmar-eliminacion-${fila.id}`}>Eliminar</button><button className="boton boton--secundario" type="button" data-cerrar-modal={`opciones-usuario-${fila.id}`}>Cancelar</button></div></dialog>
          <dialog id={`confirmar-desactivacion-${fila.id}`} className="modal-confirmacion modal-confirmacion--motivo"><h2>¿Desactivar esta cuenta?</h2><p>Quedará inactiva, pero podrá reactivarse. Indicá el motivo.</p><form method="post" action={fila.desactivar}><input type="hidden" name="csrfmiddlewaretoken" value={csrf}/><label>Motivo<textarea name="motivo" required maxLength="1000" rows="3"/></label><div className="modal-confirmacion__acciones"><button className="boton boton--secundario" type="button" data-cerrar-modal={`confirmar-desactivacion-${fila.id}`}>Cancelar</button><button className="boton boton--peligro-solid" type="submit">Confirmar desactivación</button></div></form></dialog>
          <dialog id={`confirmar-eliminacion-${fila.id}`} className="modal-confirmacion modal-confirmacion--motivo"><h2>¿Eliminar este usuario?</h2><p>No se borrarán sus datos ni su historial. No podrá reactivarse desde este panel.</p><form method="post" action={fila.eliminar}><input type="hidden" name="csrfmiddlewaretoken" value={csrf}/><label>Motivo<textarea name="motivo" required maxLength="1000" rows="3"/></label><div className="modal-confirmacion__acciones"><button className="boton boton--secundario" type="button" data-cerrar-modal={`confirmar-eliminacion-${fila.id}`}>Cancelar</button><button className="boton boton--peligro-solid" type="submit">Eliminar</button></div></form></dialog>
        </>}
        {fila.reactivar && (
          <>
            <button className="boton boton--reactivar usuario-accion-estado" type="button" data-confirmar-modal={`confirmar-reactivacion-${fila.id}`}>
              Reactivar
            </button>
            <dialog id={`confirmar-reactivacion-${fila.id}`} className="modal-confirmacion" aria-labelledby={`titulo-reactivacion-${fila.id}`} aria-describedby={`descripcion-reactivacion-${fila.id}`}>
              <h2 id={`titulo-reactivacion-${fila.id}`}>¿Reactivar esta cuenta?</h2>
              <p id={`descripcion-reactivacion-${fila.id}`}>La cuenta de {fila.nombre} volverá a estar disponible.</p>
              <div className="modal-confirmacion__acciones">
                <button className="boton boton--secundario" type="button" data-cerrar-modal={`confirmar-reactivacion-${fila.id}`} autoFocus>Cancelar</button>
                <form method="post" action={fila.reactivar}>
                  <input type="hidden" name="csrfmiddlewaretoken" value={csrf} />
                  <button className="boton boton--reactivar" type="submit">Confirmar reactivación</button>
                </form>
              </div>
            </dialog>
          </>
        )}
        {fila.invitar && (
          <form method="post" action={fila.invitar}>
            <input type="hidden" name="csrfmiddlewaretoken" value={csrf} />
            <button className="boton boton--primario" type="submit">Reenviar activación</button>
          </form>
        )}
      </TableCell>
    </TableRow>
  );
}

function Tabla({ datos }) {
  const padron = datos.tipo === 'padron';
  const encabezados = padron
    ? ['Estudiante', 'Legajo', 'Correo', 'Cátedras', ...(datos.admin ? ['Acción'] : [])]
    : ['Nombre y apellido', 'Correo', 'Rol', 'Estado', 'Acciones'];
  return (
    <TableContainer role="region" aria-label={padron ? 'Estudiantes del padrón' : 'Cuentas del sistema'} tabIndex={0}>
      <Table sx={{ backgroundColor: "white" }}>
        <caption className="py-3 text-left">
          {padron ? `Inscripciones · ${datos.total} resultados` : `${datos.total} cuentas`}
        </caption>
        <TableHead>
          <TableRow>
            {encabezados.map(titulo => (
              <TableCell component="th" scope="col" key={titulo} align={titulo === 'Acciones' || (padron && ['Estudiante', 'Legajo'].includes(titulo)) ? 'center' : 'left'}>
                {titulo}
              </TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {datos.filas.length === 0 ? (
            <TableRow>
              <TableCell colSpan={encabezados.length}>
                {padron ? 'No hay inscripciones para estos filtros.' : 'No hay usuarios registrados.'}
              </TableCell>
            </TableRow>
          ) : datos.filas.map(fila => (
            padron
              ? <FilaPadron key={fila.id} fila={fila} admin={datos.admin} />
              : <FilaUsuario key={fila.id} fila={fila} csrf={datos.csrf} />
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

function montar(selector, atributo, Componente) {
  for (const nodo of document.querySelectorAll(selector)) {
    const fuente = document.getElementById(nodo.dataset[atributo]);
    if (!fuente) continue;
    const datos = JSON.parse(fuente.textContent);
    createRoot(nodo).render(<ThemeProvider theme={tema}><Componente datos={datos} cancelar={nodo.dataset.cancelar} volver={nodo.dataset.volver} /></ThemeProvider>);
  }
}

montar('[data-react-formulario]', 'reactFormulario', Formulario);
montar('[data-react-tabla]', 'reactTabla', Tabla);
document.addEventListener('sct:actualizar-tabla', () => montar('[data-react-tabla]', 'reactTabla', Tabla));
