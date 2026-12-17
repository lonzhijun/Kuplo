"""Single policy boundary for the beta. No checkout, billing SDK, or account lookup."""

def current():
    return {
        'schema': 1,
        'plan': 'beta',
        'subscription': 'disabled',
        'features': {'creator_search': True, 'byok': True},
    }


def require(feature):
    if current()['features'].get(feature) is not True:
        raise ValueError('当前方案未开通此功能')
