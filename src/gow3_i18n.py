#!/usr/bin/env python3
"""Traductions de l'interface et des erreurs (anglais, français, espagnol).

L'anglais est la langue par défaut. La langue courante est un état global du
module : l'interface appelle set_language() au démarrage et à chaque changement,
et les deux modules (interface et moteur) lisent les textes avec tr().
"""
from __future__ import annotations

LANGUAGE_NAMES = {"en": "English", "fr": "Français", "es": "Español"}
DEFAULT_LANGUAGE = "en"

_current = DEFAULT_LANGUAGE


def set_language(code: str) -> str:
    """Fixe la langue courante ; une valeur inconnue retombe sur l'anglais."""
    global _current
    _current = code if code in LANGUAGE_NAMES else DEFAULT_LANGUAGE
    return _current


def get_language() -> str:
    """Renvoie le code de la langue courante (en, fr ou es)."""
    return _current


def tr(key: str, **values: object) -> str:
    """Renvoie le texte traduit de key, avec les valeurs formatées."""
    table = TEXTS.get(_current) or TEXTS[DEFAULT_LANGUAGE]
    text = table.get(key)
    if text is None:
        text = TEXTS[DEFAULT_LANGUAGE].get(key, key)
    if values:
        try:
            return text.format(**values)
        except (KeyError, IndexError, ValueError):
            return text
    return text


TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "app.name": "Gears 3 — Stats Editor",
        "title.no_file": "(no file)",
        "button.open": "Open…",
        "button.save": "Save",
        "button.save_as": "Save as…",
        "button.clear": "Clear",
        "button.apply": "Apply",
        "button.add": "Add",
        "label.profile": "Profile:",
        "label.xuid": "XUID:",
        "label.xuid_hint": "(required if compressed)",
        "label.filter": "Filter:",
        "label.language": "Language:",
        "label.frame_edit": "Edit an entry",
        "label.id_or_name": "ID or name:",
        "label.type": "Type:",
        "label.value": "Value:",
        "hint.edit": "Select a row to fill the fields. Boolean entries "
        "(true/false) are read-only and kept as they are.",
        "type.auto": "Auto",
        "type.int": "Integer",
        "type.float": "Float",
        "profile.custom": "Custom…",
        "tree.id": "ID",
        "tree.names": "Names",
        "tree.type": "Type",
        "tree.value": "Value",
        "status.no_file": "Open a PlayerStorage.dat (or a copy).",
        "status.count": "{shown} / {total} entry(ies)",
        "status.hash_not_checked": "Compressed file without XUID: SHA-1 not "
        "checked, enter the XUID before saving.",
        "status.hash_checked": "SHA-1 checked.",
        "status.nulled": "{count} null block(s) kept as is.",
        "status.packaged_format": "Compressed format: the file stays compressed.",
        "status.raw_format": "Raw format: the file stays raw.",
        "status.bool_selected": "Boolean entry: read-only, kept as is when saving.",
        "status.selected": "0x{id:04X} — {name}",
        "status.added": "Added: 0x{id:04X} = {value}",
        "status.modified": "Modified: 0x{id:04X} = {value}",
        "status.no_change": "Nothing to save.",
        "status.written": "Written: {path}{note}",
        "status.backup_note": " backup: {name}",
        "status.file_missing": "File not found: {path}",
        "dialog.unsaved": "Unsaved changes",
        "dialog.open_title": "Open a PlayerStorage.dat",
        "dialog.reopen": "Reopen the last file",
        "dialog.save_as_title": "Save as",
        "dialog.read_failed": "Cannot read",
        "dialog.write_failed": "Cannot save",
        "dialog.bad_xuid": "Invalid XUID",
        "dialog.bad_id": "Invalid ID",
        "dialog.bad_value": "Invalid value",
        "dialog.readonly": "Read-only",
        "dialog.missing": "Entry missing",
        "dialog.existing": "Entry exists",
        "dialog.no_file": "No file",
        "dialog.overwrite": "Overwrite the file",
        "dialog.replace": "Replace",
        "dialog.xuid_differs": "Different XUID",
        "dialog.verify": "Verification",
        "body.unsaved": "Some changes are not saved. Continue and lose them?",
        "body.hash_error": "The SHA-1 does not match: wrong XUID, or altered "
        "file.\nCheck the XUID; otherwise open the file without modifying it "
        "if it is a copy of another profile.",
        "body.open_first": "Open a PlayerStorage.dat first.",
        "body.reopen": "Open the last file again?\n{path}",
        "body.bad_id_range": "The ID must fit in 32 bits "
        "(0x00000000 to 0xFFFFFFFF).",
        "body.bool_readonly": "0x{id:04X} is a boolean entry: it cannot be "
        "modified here.",
        "body.missing_entry": "No entry 0x{id:04X}: use Add to create it.",
        "body.existing_entry": "0x{id:04X} already exists: use Apply to "
        "modify it.",
        "body.xuid_required": "An XUID is required to rewrite a compressed "
        "file (the SHA-1 depends on it).",
        "body.xuid_differs": "The entered XUID ({entered}) differs from the "
        "file one ({loaded}).\nThe file will only be readable by that XUID. "
        "Continue?",
        "body.write_refused": "Write refused:\n{error}",
        "body.verify_failed": "The file was written but cannot be read "
        "back:\n{error}",
        "body.backup_exists": "\n\nA backup {name} exists.",
        "body.no_dat": "No PlayerStorage.dat file in: {path}",
        "body.cancelled": "Saving cancelled.",
        "body.overwrite_in_place": "Overwrite {name}?\n\nA backup {name}.bak "
        "will be created before writing.",
        "body.replace_ask": "{name} already exists. Replace it?",
        "filetype.player_storage": "PlayerStorage",
        "filetype.all": "All files",
        "xuid.invalid_number": "Invalid XUID: enter a decimal number or 0x…",
        "xuid.out_of_range": "XUID outside the 64-bit range",
        "value.empty": "empty value",
        "value.invalid_float": "Invalid float: {text}",
        "value.not_finite": "Non-finite float (NaN/infinity)",
        "value.float_out_of_range": "Value outside the float32 range",
        "value.invalid_int": "Invalid integer (int32 or 0x…): {text}",
        "value.int_out_of_range": "Value outside the int32 range",
        "eng.lzo_truncated_input": "LZO1X: truncated input",
        "eng.lzo_negative_length": "LZO1X: negative length",
        "eng.lzo_output_too_large": "LZO1X: output too large",
        "eng.lzo_excessive_length": "LZO1X: excessive length",
        "eng.lzo_zero_distance": "LZO1X: zero distance",
        "eng.lzo_distance_before_start": "LZO1X: distance before the start",
        "eng.lzo_output_size_refused": "LZO1X: output size refused",
        "eng.lzo_input_too_short": "LZO1X: input too short",
        "eng.lzo_bad_end_marker": "LZO1X: invalid end marker",
        "eng.lzo_size_mismatch": "LZO1X: {produced} bytes produced, "
        "{expected} expected",
        "eng.unknown_type": "PlayerStorage: unknown type 0x{dtype:02X}",
        "eng.xuid_required": "PlayerStorage: an XUID is required to rewrite "
        "a compressed file (the SHA-1 depends on it)",
        "eng.xuid_out_of_range": "PlayerStorage: XUID outside the 64-bit range",
        "eng.file_too_short": "PlayerStorage: file too short",
        "eng.implausible_count": "PlayerStorage: implausible entry count "
        "({count})",
        "eng.entry_truncated": "PlayerStorage: entry {index} truncated",
        "eng.null_block_truncated": "PlayerStorage: null block {index} "
        "truncated",
        "eng.bool_truncated": "PlayerStorage: boolean 0x{id:04X} truncated",
        "eng.entry_id_truncated": "PlayerStorage: entry 0x{id:04X} truncated",
        "eng.unknown_type_for_id": "PlayerStorage: unknown type 0x{dtype:02X} "
        "for ID 0x{id:04X}",
        "eng.compressed_too_short": "PlayerStorage: compressed file too short",
        "eng.decompressed_size_refused": "PlayerStorage: decompressed size "
        "refused ({size})",
        "eng.hash_mismatch": "PlayerStorage: wrong SHA-1 (bad XUID, or "
        "altered file)",
        "eng.unknown_id": "Unknown ID/name: {token}",
    },
    "fr": {
        "app.name": "Gears 3 — Éditeur de statistiques",
        "title.no_file": "(aucun fichier)",
        "button.open": "Ouvrir…",
        "button.save": "Enregistrer",
        "button.save_as": "Enregistrer sous…",
        "button.clear": "Effacer",
        "button.apply": "Appliquer",
        "button.add": "Ajouter",
        "label.profile": "Profil :",
        "label.xuid": "XUID :",
        "label.xuid_hint": "(requis si compressé)",
        "label.filter": "Filtrer :",
        "label.language": "Langue :",
        "label.frame_edit": "Modifier une entrée",
        "label.id_or_name": "ID ou nom :",
        "label.type": "Type :",
        "label.value": "Valeur :",
        "hint.edit": "Sélectionne une ligne pour remplir les champs. Les "
        "entrées booléennes (true/false) sont en lecture seule et conservées "
        "telles quelles.",
        "type.auto": "Auto",
        "type.int": "Entier",
        "type.float": "Flottant",
        "profile.custom": "Personnalisé…",
        "tree.id": "ID",
        "tree.names": "Noms",
        "tree.type": "Type",
        "tree.value": "Valeur",
        "status.no_file": "Ouvre un PlayerStorage.dat (ou une copie).",
        "status.count": "{shown} / {total} entrée(s)",
        "status.hash_not_checked": "Fichier compressé sans XUID : SHA-1 non "
        "vérifié, renseigne le XUID avant d'enregistrer.",
        "status.hash_checked": "SHA-1 vérifié.",
        "status.nulled": "{count} bloc(s) nul(s) conservés tel quel.",
        "status.packaged_format": "Format compressé : le fichier restera "
        "compressé.",
        "status.raw_format": "Format brut : le fichier restera brut.",
        "status.bool_selected": "Entrée booléenne : lecture seule, conservée "
        "telle quelle à l'enregistrement.",
        "status.selected": "0x{id:04X} — {name}",
        "status.added": "Ajoutée : 0x{id:04X} = {value}",
        "status.modified": "Modifiée : 0x{id:04X} = {value}",
        "status.no_change": "Aucune modification à enregistrer.",
        "status.written": "Écrit : {path}{note}",
        "status.backup_note": " sauvegarde : {name}",
        "status.file_missing": "Fichier introuvable : {path}",
        "dialog.unsaved": "Modifications non enregistrées",
        "dialog.open_title": "Ouvrir un PlayerStorage.dat",
        "dialog.reopen": "Recharger le dernier fichier",
        "dialog.save_as_title": "Enregistrer sous",
        "dialog.read_failed": "Lecture impossible",
        "dialog.write_failed": "Enregistrement impossible",
        "dialog.bad_xuid": "XUID invalide",
        "dialog.bad_id": "ID invalide",
        "dialog.bad_value": "Valeur invalide",
        "dialog.readonly": "Lecture seule",
        "dialog.missing": "Entrée absente",
        "dialog.existing": "Entrée existante",
        "dialog.no_file": "Aucun fichier",
        "dialog.overwrite": "Écraser le fichier",
        "dialog.replace": "Remplacer",
        "dialog.xuid_differs": "XUID différent",
        "dialog.verify": "Vérification",
        "body.unsaved": "Des modifications ne sont pas enregistrées. "
        "Continuer et les perdre ?",
        "body.hash_error": "Le SHA-1 ne correspond pas : mauvais XUID, ou "
        "fichier altéré.\nVérifie le XUID ; sinon ouvre le fichier sans le "
        "modifier si c'est la copie d'un autre profil.",
        "body.open_first": "Ouvre d'abord un PlayerStorage.dat.",
        "body.reopen": "Recharger le dernier fichier ?\n{path}",
        "body.bad_id_range": "L'ID doit tenir sur 32 bits "
        "(0x00000000 à 0xFFFFFFFF).",
        "body.bool_readonly": "0x{id:04X} est une entrée booléenne : elle "
        "n'est pas modifiable ici.",
        "body.missing_entry": "Aucune entrée 0x{id:04X} : utilise Ajouter "
        "pour la créer.",
        "body.existing_entry": "0x{id:04X} existe déjà : utilise Appliquer "
        "pour la modifier.",
        "body.xuid_required": "XUID obligatoire pour réécrire un fichier "
        "compressé (le SHA-1 en dépend).",
        "body.xuid_differs": "Le XUID saisi ({entered}) diffère de celui du "
        "fichier ({loaded}).\nLe fichier ne sera lisible que par ce XUID. "
        "Continuer ?",
        "body.write_refused": "Écriture refusée :\n{error}",
        "body.verify_failed": "Le fichier a été écrit mais ne se relit "
        "pas :\n{error}",
        "body.backup_exists": "\n\nUne sauvegarde {name} existe.",
        "body.no_dat": "Aucun fichier PlayerStorage.dat dans : {path}",
        "body.cancelled": "Enregistrement annulé.",
        "body.overwrite_in_place": "Écraser {name} ?\n\nUne sauvegarde "
        "{name}.bak sera créée avant l'écriture.",
        "body.replace_ask": "{name} existe déjà. Le remplacer ?",
        "filetype.player_storage": "PlayerStorage",
        "filetype.all": "Tous les fichiers",
        "xuid.invalid_number": "XUID invalide : indique un nombre décimal ou "
        "0x…",
        "xuid.out_of_range": "XUID hors de la plage 64 bits",
        "value.empty": "valeur vide",
        "value.invalid_float": "valeur flottante invalide : {text}",
        "value.not_finite": "valeur flottante non finie (NaN/infini)",
        "value.float_out_of_range": "valeur hors de la plage float32",
        "value.invalid_int": "valeur entière invalide (int32 ou 0x...) : "
        "{text}",
        "value.int_out_of_range": "valeur hors de la plage int32",
        "eng.lzo_truncated_input": "LZO1X : entrée tronquée",
        "eng.lzo_negative_length": "LZO1X : longueur négative",
        "eng.lzo_output_too_large": "LZO1X : sortie trop grande",
        "eng.lzo_excessive_length": "LZO1X : longueur excessive",
        "eng.lzo_zero_distance": "LZO1X : distance nulle",
        "eng.lzo_distance_before_start": "LZO1X : distance avant le début",
        "eng.lzo_output_size_refused": "LZO1X : taille de sortie refusée",
        "eng.lzo_input_too_short": "LZO1X : entrée trop courte",
        "eng.lzo_bad_end_marker": "LZO1X : marqueur de fin invalide",
        "eng.lzo_size_mismatch": "LZO1X : {produced} octets produits, "
        "{expected} attendus",
        "eng.unknown_type": "PlayerStorage : type inconnu 0x{dtype:02X}",
        "eng.xuid_required": "PlayerStorage : XUID obligatoire pour réécrire "
        "un fichier compressé (le SHA-1 en dépend)",
        "eng.xuid_out_of_range": "PlayerStorage : XUID hors de la plage 64 bits",
        "eng.file_too_short": "PlayerStorage : fichier trop court",
        "eng.implausible_count": "PlayerStorage : nombre d'entrées "
        "invraisemblable ({count})",
        "eng.entry_truncated": "PlayerStorage : entrée {index} tronquée",
        "eng.null_block_truncated": "PlayerStorage : bloc nul {index} tronqué",
        "eng.bool_truncated": "PlayerStorage : booléen 0x{id:04X} tronqué",
        "eng.entry_id_truncated": "PlayerStorage : entrée 0x{id:04X} tronquée",
        "eng.unknown_type_for_id": "PlayerStorage : type inconnu "
        "0x{dtype:02X} pour l'ID 0x{id:04X}",
        "eng.compressed_too_short": "PlayerStorage : fichier compressé trop "
        "court",
        "eng.decompressed_size_refused": "PlayerStorage : taille décompressée "
        "refusée ({size})",
        "eng.hash_mismatch": "PlayerStorage : SHA-1 incorrect (mauvais XUID, "
        "ou fichier altéré)",
        "eng.unknown_id": "ID/nom inconnu : {token}",
    },
    "es": {
        "app.name": "Gears 3 — Editor de estadísticas",
        "title.no_file": "(ningún archivo)",
        "button.open": "Abrir…",
        "button.save": "Guardar",
        "button.save_as": "Guardar como…",
        "button.clear": "Limpiar",
        "button.apply": "Aplicar",
        "button.add": "Añadir",
        "label.profile": "Perfil:",
        "label.xuid": "XUID:",
        "label.xuid_hint": "(requerido si está comprimido)",
        "label.filter": "Filtrar:",
        "label.language": "Idioma:",
        "label.frame_edit": "Modificar una entrada",
        "label.id_or_name": "ID o nombre:",
        "label.type": "Tipo:",
        "label.value": "Valor:",
        "hint.edit": "Selecciona una fila para rellenar los campos. Las "
        "entradas booleanas (true/false) son de solo lectura y se conservan "
        "tal cual.",
        "type.auto": "Auto",
        "type.int": "Entero",
        "type.float": "Flotante",
        "profile.custom": "Personalizado…",
        "tree.id": "ID",
        "tree.names": "Nombres",
        "tree.type": "Tipo",
        "tree.value": "Valor",
        "status.no_file": "Abre un PlayerStorage.dat (o una copia).",
        "status.count": "{shown} / {total} entrada(s)",
        "status.hash_not_checked": "Archivo comprimido sin XUID: SHA-1 no "
        "verificado, introduce el XUID antes de guardar.",
        "status.hash_checked": "SHA-1 verificado.",
        "status.nulled": "{count} bloque(s) nulo(s) conservados tal cual.",
        "status.packaged_format": "Formato comprimido: el archivo seguirá "
        "comprimido.",
        "status.raw_format": "Formato sin comprimir: el archivo seguirá sin "
        "comprimir.",
        "status.bool_selected": "Entrada booleana: solo lectura, se conserva "
        "tal cual al guardar.",
        "status.selected": "0x{id:04X} — {name}",
        "status.added": "Añadida: 0x{id:04X} = {value}",
        "status.modified": "Modificada: 0x{id:04X} = {value}",
        "status.no_change": "Nada que guardar.",
        "status.written": "Escrito: {path}{note}",
        "status.backup_note": " copia de seguridad: {name}",
        "status.file_missing": "Archivo no encontrado: {path}",
        "dialog.unsaved": "Cambios sin guardar",
        "dialog.open_title": "Abrir un PlayerStorage.dat",
        "dialog.reopen": "Volver a abrir el último archivo",
        "dialog.save_as_title": "Guardar como",
        "dialog.read_failed": "No se puede leer",
        "dialog.write_failed": "No se puede guardar",
        "dialog.bad_xuid": "XUID no válido",
        "dialog.bad_id": "ID no válido",
        "dialog.bad_value": "Valor no válido",
        "dialog.readonly": "Solo lectura",
        "dialog.missing": "Entrada ausente",
        "dialog.existing": "Entrada existente",
        "dialog.no_file": "Ningún archivo",
        "dialog.overwrite": "Sobrescribir el archivo",
        "dialog.replace": "Reemplazar",
        "dialog.xuid_differs": "XUID diferente",
        "dialog.verify": "Verificación",
        "body.unsaved": "Hay cambios sin guardar. ¿Continuar y perderlos?",
        "body.hash_error": "El SHA-1 no coincide: XUID incorrecto o archivo "
        "alterado.\nComprueba el XUID; de lo contrario, abre el archivo sin "
        "modificarlo si es una copia de otro perfil.",
        "body.open_first": "Abre primero un PlayerStorage.dat.",
        "body.reopen": "¿Volver a abrir el último archivo?\n{path}",
        "body.bad_id_range": "El ID debe caber en 32 bits "
        "(0x00000000 a 0xFFFFFFFF).",
        "body.bool_readonly": "0x{id:04X} es una entrada booleana: no se "
        "puede modificar aquí.",
        "body.missing_entry": "Ninguna entrada 0x{id:04X}: usa Añadir para "
        "crearla.",
        "body.existing_entry": "0x{id:04X} ya existe: usa Aplicar para "
        "modificarla.",
        "body.xuid_required": "Se requiere un XUID para reescribir un archivo "
        "comprimido (el SHA-1 depende de él).",
        "body.xuid_differs": "El XUID introducido ({entered}) difiere del del "
        "archivo ({loaded}).\nEl archivo solo será legible con ese XUID. "
        "¿Continuar?",
        "body.write_refused": "Escritura rechazada:\n{error}",
        "body.verify_failed": "Se escribió el archivo, pero no se puede volver "
        "a leer:\n{error}",
        "body.backup_exists": "\n\nExiste una copia de seguridad {name}.",
        "body.no_dat": "Ningún archivo PlayerStorage.dat en: {path}",
        "body.cancelled": "Guardado cancelado.",
        "body.overwrite_in_place": "¿Sobrescribir {name}?\n\nSe creará una "
        "copia de seguridad {name}.bak antes de escribir.",
        "body.replace_ask": "{name} ya existe. ¿Reemplazarlo?",
        "filetype.player_storage": "PlayerStorage",
        "filetype.all": "Todos los archivos",
        "xuid.invalid_number": "XUID no válido: introduce un número decimal "
        "o 0x…",
        "xuid.out_of_range": "XUID fuera del rango de 64 bits",
        "value.empty": "valor vacío",
        "value.invalid_float": "flotante no válido: {text}",
        "value.not_finite": "flotante no finito (NaN/infinito)",
        "value.float_out_of_range": "valor fuera del rango float32",
        "value.invalid_int": "entero no válido (int32 o 0x…): {text}",
        "value.int_out_of_range": "valor fuera del rango int32",
        "eng.lzo_truncated_input": "LZO1X: entrada truncada",
        "eng.lzo_negative_length": "LZO1X: longitud negativa",
        "eng.lzo_output_too_large": "LZO1X: salida demasiado grande",
        "eng.lzo_excessive_length": "LZO1X: longitud excesiva",
        "eng.lzo_zero_distance": "LZO1X: distancia nula",
        "eng.lzo_distance_before_start": "LZO1X: distancia antes del inicio",
        "eng.lzo_output_size_refused": "LZO1X: tamaño de salida rechazado",
        "eng.lzo_input_too_short": "LZO1X: entrada demasiado corta",
        "eng.lzo_bad_end_marker": "LZO1X: marcador de fin no válido",
        "eng.lzo_size_mismatch": "LZO1X: {produced} bytes producidos, se "
        "esperaban {expected}",
        "eng.unknown_type": "PlayerStorage: tipo desconocido 0x{dtype:02X}",
        "eng.xuid_required": "PlayerStorage: se requiere un XUID para "
        "reescribir un archivo comprimido (el SHA-1 depende de él)",
        "eng.xuid_out_of_range": "PlayerStorage: XUID fuera del rango de 64 "
        "bits",
        "eng.file_too_short": "PlayerStorage: archivo demasiado corto",
        "eng.implausible_count": "PlayerStorage: número de entradas "
        "inverosímil ({count})",
        "eng.entry_truncated": "PlayerStorage: entrada {index} truncada",
        "eng.null_block_truncated": "PlayerStorage: bloque nulo {index} "
        "truncado",
        "eng.bool_truncated": "PlayerStorage: booleano 0x{id:04X} truncado",
        "eng.entry_id_truncated": "PlayerStorage: entrada 0x{id:04X} truncada",
        "eng.unknown_type_for_id": "PlayerStorage: tipo desconocido "
        "0x{dtype:02X} para el ID 0x{id:04X}",
        "eng.compressed_too_short": "PlayerStorage: archivo comprimido "
        "demasiado corto",
        "eng.decompressed_size_refused": "PlayerStorage: tamaño descomprimido "
        "rechazado ({size})",
        "eng.hash_mismatch": "PlayerStorage: SHA-1 incorrecto (XUID erróneo o "
        "archivo alterado)",
        "eng.unknown_id": "ID/nombre desconocido: {token}",
    },
}
