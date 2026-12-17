"""Phase 4 verification suite: Organization-level data isolation."""

import io
import os
import shutil
import sys
import uuid
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import app as flask_app
from core.artifact_store import ARTIFACTS_ROOT, load_model_artifact
from core.db import get_database


def _register_company(tag):
    client = flask_app.app.test_client()
    csrf = client.get('/auth/csrf-token').get_json()['csrf_token']
    res = client.post(
        '/auth/register-company',
        headers={'X-CSRF-Token': csrf},
        json={
            'company_name': f'Isolation Co {tag}',
            'full_name': f'Admin {tag}',
            'email': f'iso_admin_{tag}@example.com',
            'password': 'AdminPassword123',
            'confirm_password': 'AdminPassword123',
        },
    )
    assert res.status_code == 201, res.get_json()
    body = res.get_json()
    return client, body['user'], body['csrf_token']


def _upload_and_train_ecommerce(client, csrf, tag, spoof_org_id=None):
    rows = [
        {
            'shopper_id': f'ISO_{tag}_{i}',
            'days_since_last_order': 95 if i % 4 == 0 else 5,
            'total_orders': 2 if i % 4 == 0 else 14,
            'order_frequency': 0.5 if i % 4 == 0 else 3.0,
            'total_spend': 1500.0 + i * 10,
            'avg_order_value': 125.0,
            'customer_tenure_days': 180,
            'churned': 1 if i % 4 == 0 else 0,
        }
        for i in range(40)
    ]
    buf = io.BytesIO(pd.DataFrame(rows).to_csv(index=False).encode('utf-8'))
    form_data = {'industry': 'ecommerce', 'file': (buf, f'iso_{tag}.csv')}
    if spoof_org_id:
        form_data['organization_id'] = spoof_org_id
    up = client.post(
        '/datasets/upload',
        headers={'X-CSRF-Token': csrf, 'X-Organization-Id': spoof_org_id or ''},
        data=form_data,
        content_type='multipart/form-data',
    )
    assert up.status_code in (200, 201), up.get_json()
    ds_id = up.get_json()['dataset_id']
    mapping = up.get_json()['mapping_suggestion']['suggested_mapping']

    m_res = client.post(
        f'/datasets/{ds_id}/mapping',
        headers={'X-CSRF-Token': csrf},
        json={'column_mapping': mapping},
    )
    assert m_res.status_code == 200, m_res.get_json()

    c_res = client.post(
        f'/datasets/{ds_id}/churn-config',
        headers={'X-CSRF-Token': csrf},
        json={
            'mode': 'explicit',
            'target_column': 'churned',
            'positive_values': [1],
            'negative_values': [0],
        },
    )
    assert c_res.status_code == 200, c_res.get_json()

    t_res = client.post(
        f'/datasets/{ds_id}/train',
        headers={'X-CSRF-Token': csrf},
        json={'selection_metric': 'roc_auc'},
    )
    assert t_res.status_code == 200, t_res.get_json()
    return ds_id


def run_tests():
    tag_a = uuid.uuid4().hex[:8]
    tag_b = uuid.uuid4().hex[:8]
    org_ids = []
    user_ids = []
    dataset_ids = []

    try:
        client_a, admin_a, csrf_a = _register_company(tag_a)
        org_a = admin_a['organization']['org_id']
        org_ids.append(org_a)
        user_ids.append(admin_a['user_id'])

        client_b, admin_b, csrf_b = _register_company(tag_b)
        org_b = admin_b['organization']['org_id']
        org_ids.append(org_b)
        user_ids.append(admin_b['user_id'])

        # 9. Spoofed organization_id during upload is ignored (server uses session org_a)
        ds_a = _upload_and_train_ecommerce(client_a, csrf_a, tag_a, spoof_org_id=org_b)
        dataset_ids.append(ds_a)
        ds_b = _upload_and_train_ecommerce(client_b, csrf_b, tag_b, spoof_org_id=org_a)
        dataset_ids.append(ds_b)
        print("9. Spoofed organization_id ignored on upload; datasets bound to session org: PASS")

        # 1 & 2. Company A and B each see only their own dataset (and NOT ibm_telco_default)
        list_a = [d['dataset_id'] for d in client_a.get('/datasets').get_json()['datasets']]
        list_b = [d['dataset_id'] for d in client_b.get('/datasets').get_json()['datasets']]
        assert list_a == [ds_a], f"Expected [{ds_a}], got {list_a}"
        assert list_b == [ds_b], f"Expected [{ds_b}], got {list_b}"
        print("1 & 2. Company A and B each see only their own datasets: PASS")

        # 3 & 4. Cross-organization dataset access rejected with 404
        for method, path in [
            ('GET', f'/datasets/{ds_b}'),
            ('GET', f'/datasets/{ds_b}/dashboard'),
            ('GET', f'/datasets/{ds_b}/model-analysis'),
            ('GET', f'/datasets/{ds_b}/analytics'),
            ('POST', f'/datasets/{ds_b}/train'),
        ]:
            resp = client_a.open(path, method=method, headers={'X-CSRF-Token': csrf_a})
            assert resp.status_code == 404, f"Expected 404 for Org A -> {method} {path}, got {resp.status_code}"
        assert client_b.get(f'/datasets/{ds_a}/dashboard').status_code == 404
        print("3 & 4. Cross-organization dataset access rejected (404): PASS")

        # 5. Cross-organization customer access rejected
        cust_b = client_b.get(f'/datasets/{ds_b}/customers').get_json()['customers'][0]['customer_id']
        assert client_a.get(f'/datasets/{ds_b}/customers').status_code == 404
        assert client_a.get(f'/datasets/{ds_b}/customers/{cust_b}').status_code == 404
        print("5. Cross-organization customer listing & detail rejected (404): PASS")

        # 6. Cross-organization model & prediction access rejected
        pred_payload = {
            'days_since_last_order': 10,
            'total_orders': 10,
            'order_frequency': 2.0,
            'total_spend': 1500.0,
            'avg_order_value': 150.0,
            'customer_tenure_days': 180,
        }
        assert client_a.post(
            f'/datasets/{ds_b}/predict',
            headers={'X-CSRF-Token': csrf_a},
            json=pred_payload,
        ).status_code == 404
        assert client_a.post(
            f'/datasets/{ds_a}/predict',
            headers={'X-CSRF-Token': csrf_a},
            json=pred_payload,
        ).status_code == 200
        try:
            load_model_artifact('ecommerce', ds_b, organization_id=org_a)
            raise AssertionError("Expected FileNotFoundError for cross-org load_model_artifact")
        except FileNotFoundError:
            pass
        print("6. Cross-organization model & prediction access rejected: PASS")

        # 7 & 8. Campaigns, reports, and financial configs are isolated
        assert client_a.get(f'/datasets/{ds_b}/campaigns').status_code == 404
        assert client_a.get(f'/datasets/{ds_b}/reports/financial_impact/csv').status_code == 404
        assert client_a.post(
            f'/datasets/{ds_b}/currency-config',
            headers={'X-CSRF-Token': csrf_a},
            json={'dataset_currency': 'INR', 'reporting_currency': 'INR', 'exchange_rate': 1, 'confirmed_by_manager': True},
        ).status_code == 404
        assert client_a.post(
            f'/datasets/{ds_b}/clv-config',
            headers={'X-CSRF-Token': csrf_a},
            json={'margin': 0.3, 'horizon_months': 12, 'currency': 'INR', 'confirmed_by_manager': True},
        ).status_code == 404
        print("7 & 8. Campaigns, reports, and financial configs isolated (404): PASS")

        # 10. Existing Analyst & Manager role permissions work within their org
        analyst_email = f'iso_analyst_{tag_a}@example.com'
        r_emp = client_a.post(
            '/admin/users',
            headers={'X-CSRF-Token': csrf_a},
            json={
                'full_name': 'Iso Analyst',
                'email': analyst_email,
                'password': 'EmpPassword123',
                'confirm_password': 'EmpPassword123',
                'role': 'analyst',
            },
        )
        assert r_emp.status_code == 201
        user_ids.append(r_emp.get_json()['user']['user_id'])
        c_an = flask_app.app.test_client()
        tok = c_an.get('/auth/csrf-token').get_json()['csrf_token']
        c_an.post('/auth/login', headers={'X-CSRF-Token': tok}, json={'email': analyst_email, 'password': 'EmpPassword123'})
        assert c_an.get(f'/datasets/{ds_a}/dashboard').status_code == 200
        assert c_an.get(f'/datasets/{ds_b}/dashboard').status_code == 404
        assert c_an.get(f'/datasets/{ds_a}/campaigns').status_code == 403
        print("10. Role permissions + org isolation work together: PASS")

        # 11. IBM Telco default dataset blocked for new orgs (404) & accessible to demo org
        assert client_a.get('/dashboard').status_code == 404
        assert client_a.get('/datasets/ibm_telco_default/dashboard').status_code == 404
        db = get_database()
        demo_org_id = flask_app.DEFAULT_TELCO_DEMO_ORG_ID
        demo_user_id = f'usr_demo_iso_{tag_a}'
        demo_email = f'demo_iso_{tag_a}@example.com'
        import bcrypt
        pw_hash = bcrypt.hashpw(b'DemoPass123', bcrypt.gensalt()).decode('utf-8')
        db['users'].insert_one({
            'user_id': demo_user_id,
            'organization_id': demo_org_id,
            'full_name': 'Demo Verifier',
            'email': demo_email,
            'password_hash': pw_hash,
            'role': 'admin',
            'is_active': True,
        })
        user_ids.append(demo_user_id)
        c_demo = flask_app.app.test_client()
        tok_d = c_demo.get('/auth/csrf-token').get_json()['csrf_token']
        c_demo.post('/auth/login', headers={'X-CSRF-Token': tok_d}, json={'email': demo_email, 'password': 'DemoPass123'})
        assert c_demo.get('/dashboard').status_code == 200
        assert 'ibm_telco_default' in [d['dataset_id'] for d in c_demo.get('/datasets').get_json()['datasets']]
        print("11. IBM Telco default dataset accessible to demo org & blocked for other orgs: PASS")
    finally:
        db = get_database()
        if user_ids:
            db['users'].delete_many({'user_id': {'$in': user_ids}})
        if org_ids:
            db['organizations'].delete_many({'org_id': {'$in': org_ids}})
        if dataset_ids:
            db['datasets'].delete_many({'dataset_id': {'$in': dataset_ids}})
        for ds_id in dataset_ids:
            for sub in ('uploads', os.path.join('models', 'ecommerce')):
                p = os.path.join(ARTIFACTS_ROOT, sub, ds_id)
                if os.path.exists(p):
                    shutil.rmtree(p, ignore_errors=True)
        print("Cleanup: Removed synthetic test orgs, users, DB records, and artifacts.")


if __name__ == '__main__':
    run_tests()
