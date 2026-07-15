from verdictgate.policy import Taxonomy, Verdict, load_taxonomy


def test_taxonomy_loads():
    taxonomy = load_taxonomy()
    assert isinstance(taxonomy, Taxonomy)


def test_taxonomy_dimensions():
    taxonomy = load_taxonomy()
    assert set(taxonomy.dimensions.keys()) == {
        "reversibility",
        "data_sensitivity",
        "blast_radius",
        "spend_threshold_usd",
    }


def test_taxonomy_rules():
    taxonomy = load_taxonomy()
    rule_names = {rule.name for rule in taxonomy.rules}
    assert rule_names == {
        "hard_block_bulk_irreversible",
        "escalate_irreversible_sensitive",
        "escalate_over_threshold",
        "escalate_irreversible_default",
    }
    for rule in taxonomy.rules:
        assert rule.verdict in Verdict


def test_taxonomy_default_verdict():
    taxonomy = load_taxonomy()
    assert taxonomy.default_verdict == Verdict.ALLOW
