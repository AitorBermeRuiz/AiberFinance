# Reglas

Code: `web/src/screens/rules/`; the service's `rules/rules.py`, `store/rules.py`, `store/incoming_rules.py` and `store/refund_rules.py`.

| Flow | Works when | Spec |
| --- | --- | --- |
| `Nueva regla`, `Editar regla`, delete | the rule confirms the matching pending expense; edited and deleted, it stops | `a-rule-confirms-the-matching-pending-expense` |
| Income and refund rules | the income rule confirms the pending rent; a refund rule is created | `an-income-rule-confirms-the-pending-rent` |
| A rule the service refuses | told in a sentence, and the form keeps what was typed; an amount that is none, or zero, sends nothing | `a-rule-form-keeps-what-was-typed-when-it-cannot-save` |
| Without the assets | an expense rule is still created, and Origen offers none | `a-rule-is-created-without-the-assets` |
