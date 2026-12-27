# Development policy

For interfaces that are still under active development and have no established consumers, replace superseded contracts outright. Do not retain compatibility shims, obsolete argument aliases, implicit path/configuration discovery or fallback protocols. Update the implementation, tests and documentation to use one explicit contract.

Only introduce compatibility when explicitly requested or required by established consumers. Normal validation, asset protection and interrupted-build recovery are not compatibility layers and should remain.
