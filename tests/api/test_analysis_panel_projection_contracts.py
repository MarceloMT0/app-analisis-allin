from allin_api.analysis_panel_cards import aggregate_card
from test_analysis_panel_cards import card_engine as card_engine
from test_analysis_panel_cards import projection_need, projection_summary
from test_analysis_panel_cards import publication as publication


def test_projection_totals_keep_absent_pending_and_resolved_groups_separate(publication):
    session, run = publication
    projection_summary(publication)
    projection_need(publication, "SOLO-RESUELTO", "2026-10-10", 24)
    projection_need(publication, "SOLO-PENDIENTE", "2026-10-11", 40, pending=True)
    session.flush()

    def totals(padron):
        data = aggregate_card(
            session,
            run,
            "projection",
            family=None,
            padron=[padron],
            scope=None,
            system=None,
            condition=None,
            date_from=None,
            date_to=None,
            states=None,
            horizon=30,
            unit=None,
            origin=None,
        )
        return tuple(data[key] for key in ("value", "unresolved", "unpriced", "cost"))

    assert totals("SOLO-RESUELTO") == (1, 0, 0, 24)
    assert totals("SOLO-PENDIENTE") == (1, 1, 0, None)
    assert totals("NO EXISTE") == (0, 0, 0, None)
