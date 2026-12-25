"""Check Qt/QGIS source compatibility without a QGIS installation."""

import ast
import configparser
from pathlib import Path


PLUGIN = Path(__file__).resolve().parents[1] / 'mirage_qgis'
QGIS_ENUM_OWNERS = {'Qgis', 'QgsMapLayerProxyModel', 'QgsProcessingParameterNumber'}


def test_plugin_uses_scoped_enums_and_current_exec():
    violations = []
    for path in sorted(PLUGIN.rglob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        nodes = list(ast.walk(tree))
        enum_owners = set(QGIS_ENUM_OWNERS)
        for node in nodes:
            if isinstance(node, ast.ImportFrom) and (node.module or '').startswith('qgis.PyQt.'):
                enum_owners.update(name.asname or name.name for name in node.names)
        scopes = {node.value for node in nodes if isinstance(node, ast.Attribute) and node.attr[:1].isupper()}
        for node in nodes:
            if not isinstance(node, ast.Attribute):
                continue
            old_enum = (isinstance(node.value, ast.Name) and node.value.id in enum_owners
                        and node.attr[:1].isupper() and not node.attr.isupper() and node not in scopes)
            if old_enum or node.attr == 'exec_':
                violations.append(f'{path.relative_to(PLUGIN)}:{node.lineno}: {ast.unparse(node)}')
    assert not violations, '\n'.join(violations)


def test_plugin_metadata_covers_qgis_3_and_4():
    metadata = configparser.ConfigParser()
    metadata.read(PLUGIN / 'metadata.txt', encoding='utf-8')
    general = metadata['general']
    assert general['qgisMinimumVersion'] == '3.40'
    assert general['qgisMaximumVersion'] == '4.99'
    assert 'supportsQt6' not in general
