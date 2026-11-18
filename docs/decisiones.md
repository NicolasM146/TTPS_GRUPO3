# Decisiones de modelado

- Se conserva el usuario de Django porque sus migraciones ya se aplicaron en
  SQLite. PerfilUsuario agrega rol, legajo y correo de padrón sin duplicar
  contraseñas. La futura activación debe usar el correo del perfil y el login de
  Django; aún no se implementaron esos flujos.
- La pertenencia al padrón se representa con Inscripcion por cursada y comisión.
  Se guarda cursada explícitamente para impedir dos inscripciones activas con
  una restricción de base de datos.
- La capacidad física y el límite SCT se guardan por separado. No se persisten
  contadores de lugares. La fórmula, los permisos, el envío de correo, la
  auditoría inmutable y la reserva transaccional pertenecen a fases posteriores.
- Las reglas que comparan relaciones se verifican mediante full_clean en el
  modelo. Los futuros servicios deben invocarlas antes de persistir los cambios.
