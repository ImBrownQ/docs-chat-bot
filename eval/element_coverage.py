"""Diagnostic of parser fragmentation: is all evidence of a question inside ONE parsed unit?
Not a bound on retrieval hit rate: a chunker may join units or split large ones."""
import os

from eval.text_match import contains_all


def supported_sources(questions, parser):
    sources = []
    for question in questions:
        suffix = os.path.splitext(question.source)[1]
        if suffix in parser.suffixes and question.source not in sources:
            sources.append(question.source)
    return sources


def parse_sources(questions, data_directory, parser):
    """{source: ParseOutput} for the sources whose format the parser supports."""
    paths = {}
    for source in supported_sources(questions, parser):
        paths[source] = os.path.join(data_directory, source)
    outputs = parser.parse_files(list(paths.values()))
    return {source: outputs[path] for source, path in paths.items()}


def units_of(outputs):
    return {source: output.units for source, output in outputs.items()}


def is_in_one_unit(question, units):
    for unit in units:
        if contains_all(unit, question.evidence):
            return True
    return False


def measure_coverage(questions, units_by_source):
    """{question id: hit} for the questions whose source was parsed."""
    results = {}
    for question in questions:
        if question.source in units_by_source:
            results[question.id] = is_in_one_unit(question, units_by_source[question.source])
    return results
