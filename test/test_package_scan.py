# Copyright 2026 Open Source Robotics Foundation, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from importlib import resources
import logging
import pathlib
from types import SimpleNamespace

from jinja2 import Template
import pytest
from rosdoc2.verbs.build.builders.nodl_builder import NodlBuilder
from rosdoc2.verbs.build.package_scan import (
    find_scan_file, load_package_scan, merge_package_llm, parse_package_scan)
import yaml

try:
    import nodl_schema  # noqa: F401
    HAVE_NODL_SCHEMA = True
except ImportError:
    HAVE_NODL_SCHEMA = False
needs_nodl_schema = pytest.mark.skipif(
    not HAVE_NODL_SCHEMA, reason='nodl_schema is not importable (needs a sourced ROS environment)')

TALKER = {
    'nodl_version': 2,
    'description': 'Publishes chatter.\n\nOne message a second.',
    'publishers': [{'name': '/chatter', 'type': 'std_msgs/msg/String',
                    'qos': {'durability': 'VOLATILE', 'history': 'SYSTEM_DEFAULT',
                            'liveliness': 'AUTOMATIC', 'reliability': 'RELIABLE'},
                    'description': 'The messages.'}],
}


def scan_data(**changes):
    data = {
        'format_version': 1,
        'package': 'my_pkg',
        'source': {'path': 'repo/my_pkg', 'version': '1.2.3'},
        'release': {'status': 'installed', 'version': '1.2.3-1noble'},
        'primary_type': 'nodes',
        'types': ['nodes', 'tools', 'launch', 'config'],
        'type_evidence': {'nodes': ['1 executables started nodes: talker'],
                          'tools': ['1 executables not seen starting a node: helper']},
        'executables': [
            {'name': 'helper', 'path': 'lib/my_pkg/helper', 'run': 'ros2 run my_pkg helper'},
            {'name': 'talker', 'path': 'lib/my_pkg/talker', 'run': 'ros2 run my_pkg talker',
             'nodes': ['talker.nodl.yaml']}],
        'nodes': {'talker.nodl.yaml': {
            'executables': [{'name': 'talker', 'node': '/talker'}], 'nodl': TALKER}},
        'generated': {'descriptions': 'openrouter/anthropic/claude-haiku-5.5'},
    }
    data.update(changes)
    return data


def write_scan(directory, data, folder='repo/my_pkg', index=True):
    path = pathlib.Path(directory) / folder / 'package_scan.yaml'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data))
    if index:
        (pathlib.Path(directory) / 'packages.yaml').write_text(yaml.safe_dump(
            {'format_version': 1, 'packages': {data['package']: folder}}))
    return path


def make_context(tmp_path, info_dir, version='1.2.3', nodl_files=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / 'package.xml').write_text('<package/>')
    for name, content in (nodl_files or {}).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return SimpleNamespace(
        configuration_file_path='<test>',
        package=SimpleNamespace(name='my_pkg', version=version,
                                filename=str(tmp_path / 'package.xml')),
        tool_options=SimpleNamespace(package_info_directory=str(info_dir)),
        use_nodl=True,
    )


def test_parse():
    scan, warnings = parse_package_scan(scan_data(), 'x.yaml', 'my_pkg')
    assert warnings == []
    assert scan.primary_type == 'nodes'
    assert scan.types == ('nodes', 'tools', 'launch', 'config')
    assert scan.type_evidence['tools'] == ('1 executables not seen starting a node: helper',)
    assert scan.source_version == '1.2.3'
    assert [e['name'] for e in scan.executables] == ['helper', 'talker']
    assert list(scan.nodes) == ['talker.nodl.yaml']
    assert scan.descriptions_by == 'openrouter/anthropic/claude-haiku-5.5'
    assert scan.release_status == 'installed'
    scan, _ = parse_package_scan(scan_data(release={'status': 'testing', 'version': '1-1'}),
                                 'x.yaml', 'my_pkg')
    assert scan.release_status == 'testing'


def test_parse_problems():
    assert parse_package_scan([], 'x', 'my_pkg')[0] is None
    scan, warnings = parse_package_scan(scan_data(format_version=2), 'x', 'my_pkg')
    assert scan is None and 'unsupported format_version 2' in warnings[0]
    scan, warnings = parse_package_scan(scan_data(), 'x', 'other_pkg')
    assert scan is None and "for package 'my_pkg', not 'other_pkg'" in warnings[0]

    scan, warnings = parse_package_scan(scan_data(
        types=['nodes', 'gizmos'], primary_type='gizmos',
        nodes={'bad.nodl.yaml': {'executables': []}}, executables='talker'), 'x', 'my_pkg')
    assert scan.types == ('nodes',)
    assert scan.primary_type == ''
    assert scan.nodes == {}
    assert warnings == ['unknown package types gizmos', "unknown primary_type 'gizmos'",
                        "expected 'executables' to be a list",
                        "node 'bad.nodl.yaml': expected a 'nodl' document"]


def test_find_with_index(tmp_path):
    path = write_scan(tmp_path, scan_data(), folder='a/b/my_pkg')
    assert find_scan_file(str(tmp_path), 'my_pkg') == str(path)
    assert find_scan_file(str(tmp_path), 'other_pkg') is None


def test_find_by_search(tmp_path):
    write_scan(tmp_path, scan_data(package='other_pkg'), folder='x/other_pkg', index=False)
    path = write_scan(tmp_path, scan_data(), folder='y/z', index=False)
    assert find_scan_file(str(tmp_path), 'my_pkg') == str(path)
    assert find_scan_file(str(tmp_path), 'missing') is None


def test_renamed_type(tmp_path):
    """Older scan files use the names description/assets and build tooling."""
    data = scan_data()
    data['types'] = ['nodes', 'description/assets', 'build tooling']
    data['primary_type'] = 'description/assets'
    data['type_evidence'] = {'description/assets': ['urdf/']}
    scan, warnings = parse_package_scan(data, 'x.yaml', 'my_pkg')
    assert scan.types == ('nodes', 'assets', 'buildtool')
    assert scan.primary_type == 'assets'
    assert scan.type_evidence == {'assets': ('urdf/',)}
    assert not any('unknown' in w for w in warnings)


def test_find_flat(tmp_path):
    path = tmp_path / 'my_pkg.package_scan.yaml'
    path.write_text(yaml.safe_dump(scan_data()))
    # packages.yaml of a flat folder maps packages to their source folders, not to files.
    (tmp_path / 'packages.yaml').write_text(yaml.safe_dump(
        {'format_version': 1, 'packages': {'my_pkg': 'repo/my_pkg', 'other_pkg': 'repo/o'}}))
    assert find_scan_file(str(tmp_path), 'my_pkg') == str(path)
    assert find_scan_file(str(tmp_path), 'other_pkg') is None


def llm_data(**changes):
    data = {
        'format_version': 1,
        'package': 'my_pkg',
        'generated': {'descriptions': 'openrouter/some-model'},
        'nodes': {'talker.nodl.yaml': {
            'description': 'Talks.\n\nOnce a second.',
            'parameters': {'rate': 'Messages per second.', 'missing': 'Not in the scan.'},
            'publishers': {'/chatter': 'Not used: the scan has a description.',
                           '/other': 'Not in the scan.'},
            'subscriptions': {'/in': 'What it listens to.'}}},
        'executables': {'lib/my_pkg/talker': {'description': 'Starts the talker.',
                                              'kind': 'node', 'usage': 'talker [-n N]'},
                        'lib/my_pkg/gone': {'description': 'Not in the scan.'}},
        'launch_files': {'launch/talk.launch.py': {
            'description': 'Starts a talker.', 'example': True,
            'arguments': {'rate': 'Messages per second.', 'name': 'Not used.'}}},
    }
    data.update(changes)
    return data


def test_merge_package_llm():
    talker = {'nodl_version': 2,
              'parameters': {'rate': {'type': 'integer'}},
              'publishers': [{'name': '/chatter', 'description': 'From the node.'}],
              'subscriptions': [{'name': '/in'}]}
    data = scan_data(
        nodes={'talker.nodl.yaml': {'executables': [], 'nodl': talker}},
        launch_files=[{'name': 'talk.launch.py', 'path': 'launch/talk.launch.py',
                       'arguments': [{'name': 'rate'},
                                     {'name': 'name', 'description': 'Its own.'}]}])
    del data['generated']
    assert merge_package_llm(data, llm_data()) is data
    spec = data['nodes']['talker.nodl.yaml']['nodl']
    assert list(spec)[:2] == ['nodl_version', 'description']
    assert spec['description'] == 'Talks.\n\nOnce a second.'
    assert spec['parameters'] == {'rate': {'type': 'integer',
                                           'description': 'Messages per second.'}}
    assert spec['publishers'] == [{'name': '/chatter', 'description': 'From the node.'}]
    assert spec['subscriptions'] == [{'name': '/in', 'description': 'What it listens to.'}]
    helper, talker_exe = data['executables']
    assert 'description' not in helper
    assert talker_exe['description'] == 'Starts the talker.'
    assert talker_exe['usage'] == 'talker [-n N]'
    launch = data['launch_files'][0]
    assert launch['description'] == 'Starts a talker.' and launch['example'] is True
    assert launch['arguments'] == [
        {'name': 'rate', 'description': 'Messages per second.', 'generated': True},
        {'name': 'name', 'description': 'Its own.'}]
    assert data['generated'] == {'descriptions': 'openrouter/some-model'}
    assert merge_package_llm(data, None) is data


def test_load_with_llm(tmp_path, caplog):
    info, llm = tmp_path / 'info', tmp_path / 'llm'
    data = scan_data()
    data['nodes']['talker.nodl.yaml']['nodl'] = {'nodl_version': 2}
    del data['generated']
    info.mkdir()
    (info / 'my_pkg.package_scan.yaml').write_text(yaml.safe_dump(data))
    llm.mkdir()
    (llm / 'my_pkg.package_llm.yaml').write_text(yaml.safe_dump(llm_data()))
    context = make_context(tmp_path, info)
    scan = load_package_scan(context)
    assert scan.descriptions_by == ''  # without --package-llm-directory: scan facts only
    assert 'description' not in scan.nodes['talker.nodl.yaml']['nodl']

    context = make_context(tmp_path, info)
    context.tool_options.package_llm_directory = str(llm)
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        scan = load_package_scan(context)
    assert 'Using package LLM file' in caplog.text
    assert scan.descriptions_by == 'openrouter/some-model'
    assert scan.nodes['talker.nodl.yaml']['nodl']['description'].startswith('Talks.')
    assert scan.executables[1]['description'] == 'Starts the talker.'


def test_load_with_wrong_llm_file(tmp_path, caplog):
    info, llm = tmp_path / 'info', tmp_path / 'llm'
    write_scan(info, scan_data())
    llm.mkdir()
    (llm / 'my_pkg.package_llm.yaml').write_text(yaml.safe_dump(llm_data(package='other')))
    context = make_context(tmp_path, info)
    context.tool_options.package_llm_directory = str(llm)
    scan = load_package_scan(context)
    assert scan.executables[1].get('description') is None
    assert 'Not using package LLM file' in caplog.text


def test_load(tmp_path, caplog):
    info = tmp_path / 'info'
    write_scan(info, scan_data())
    context = make_context(tmp_path, info, version='1.3.0')
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        scan = load_package_scan(context)
    assert scan.primary_type == 'nodes'
    assert 'was made from version 1.2.3 of my_pkg, but this is version 1.3.0' in caplog.text
    assert load_package_scan(context) is scan  # read once


def test_load_without_option(tmp_path):
    context = make_context(tmp_path, '')
    assert load_package_scan(context) is None
    del context.tool_options
    del context._package_scan
    assert load_package_scan(context) is None


def test_load_missing_directory(tmp_path, caplog):
    context = make_context(tmp_path, tmp_path / 'missing')
    assert load_package_scan(context) is None
    assert 'does not exist' in caplog.text


def render_index(**variables):
    template = resources.files('rosdoc2.verbs.build.builders').joinpath(
        'index.rst.jinja').read_text()
    values = {'package': SimpleNamespace(name='my_pkg', description='A package.'),
              'interface_counts': {'msg': 0, 'srv': 0, 'action': 0},
              'package_depends': []}
    values.update(variables)
    return Template(template).render(values)


def test_index_reports_type():
    text = render_index(package_primary_type='nodes',
                        package_other_types=['tools', 'launch', 'config'])
    assert '**Package type:** nodes (also tools, launch, config)' in text
    assert '**Package type:** interfaces\n' in render_index(
        package_primary_type='interfaces', package_other_types=[])
    assert 'Package type' not in render_index()
    assert 'ros2-testing' not in text
    testing = render_index(package_primary_type='nodes', package_from_testing=True)
    assert 'scanned from the ros2-testing apt repository' in testing


@needs_nodl_schema
def test_nodl_builder_uses_scan_nodes(tmp_path, caplog):
    info = tmp_path / 'info'
    write_scan(info, scan_data())
    context = make_context(tmp_path / 'pkg', info)
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        output_dir = pathlib.Path(NodlBuilder('nodl', {}, context).build(
            doc_build_folder=str(tmp_path / 'build'),
            output_staging_directory=str(tmp_path / 'staging')))
    assert 'Using 1 NoDL documents from the package scan file' in caplog.text
    talker = (output_dir / 'talker.rst').read_text()
    assert talker.startswith('.. Generated by rosdoc2 from the NoDL document '
                             'talker.nodl.yaml in ')
    assert 'This interface was recorded by running the released package\\,' in talker
    assert 'written by a language model from the package' in talker
    assert 'haiku' not in talker
    assert 'Started by ``ros2 run my_pkg talker``, as node ``/talker``.' in talker
    assert 'Publishes chatter\\.' in talker
    assert '``/chatter``' in talker


@needs_nodl_schema
def test_nodl_builder_prefers_own_documents(tmp_path, caplog):
    info = tmp_path / 'info'
    write_scan(info, scan_data())
    own = 'nodl_version: 2\ndescription: Written by the maintainers.\n' \
        'publishers:\n  - name: /chatter\n    type: std_msgs/msg/String\n' \
        '    qos: {durability: VOLATILE, history: SYSTEM_DEFAULT, liveliness: AUTOMATIC,\n' \
        '          reliability: RELIABLE}\n'
    context = make_context(tmp_path / 'pkg', info,
                           nodl_files={'nodl/talker.nodl.yaml': own})
    with caplog.at_level(logging.INFO, logger='rosdoc2'):
        output_dir = pathlib.Path(NodlBuilder('nodl', {}, context).build(
            doc_build_folder=str(tmp_path / 'build'),
            output_staging_directory=str(tmp_path / 'staging')))
    assert "Using the package's own NoDL document for 'talker'" in caplog.text
    talker = (output_dir / 'talker.rst').read_text()
    assert 'Written by the maintainers\\.' in talker
    assert 'recorded by running the released package' not in talker


def test_empty_type():
    """The 'empty' type (a package that installs nothing of its own) is known."""
    scan, warnings = parse_package_scan(
        {'format_version': 1, 'package': 'p', 'primary_type': 'empty', 'types': ['empty']},
        'x.yaml', 'p')
    assert warnings == []
    assert scan.primary_type == 'empty'
    assert scan.types == ('empty',)


@needs_nodl_schema
def test_nodl_builder_shows_scan_components(tmp_path):
    info = tmp_path / 'info'
    data = scan_data()
    data['nodes']['talker.nodl.yaml']['components'] = [
        {'class': 'my_pkg::Talker', 'node': '/talker'}, {'node': 'no class'}]
    write_scan(info, data)
    context = make_context(tmp_path / 'pkg', info)
    output_dir = pathlib.Path(NodlBuilder('nodl', {}, context).build(
        doc_build_folder=str(tmp_path / 'build'),
        output_staging_directory=str(tmp_path / 'staging')))
    talker = (output_dir / 'talker.rst').read_text()
    assert ('Created by loading a component: '
            '``ros2 component load <container> my_pkg my_pkg::Talker``, as node ``/talker``.'
            ) in talker
