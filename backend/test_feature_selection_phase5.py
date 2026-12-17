"""Phase 5 verification suite: Intelligent Churn Target Detection & Feature Selection."""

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
from core.feature_selector import analyze_feature_candidates, detect_churn_target
from industries.registry import get_industry_profile


def run_tests():
    tag = uuid.uuid4().hex[:8]
    org_id = None
    user_id = None
    created_ds_ids = []

    try:
        # 1. Unit tests for target detection across Telco Yes/No, 1/0, ambiguous, Payment Method guard, and all 4 industries
        telco_profile = get_industry_profile('telco')

        df_yes_no = pd.DataFrame({
            'CustomerID': ['C1', 'C2', 'C3', 'C4'],
            'Payment Method': ['Electronic check', 'Mailed check', 'Electronic check', 'Bank transfer'],
            'Country': ['United States', 'United States', 'United States', 'United States'],
            'Gender': ['Female', 'Male', 'Female', 'Male'],
            'Churn Label': ['Yes', 'No', 'Yes', 'No'],
            'Churn Score': [85, 20, 90, 15],
            'Churn Reason': ['Competitor', 'None', 'Price', 'None'],
        })
        det_yn = detect_churn_target(df_yes_no, telco_profile)
        assert det_yn['status'] == 'detected' and det_yn['recommended_target'] == 'Churn Label'
        assert det_yn['positive_values'] == ['Yes'] and det_yn['negative_values'] == ['No']

        df_one_zero = pd.DataFrame({
            'CustomerID': ['C1', 'C2'],
            'Payment Method': ['Electronic check', 'Mailed check'],
            'Churn Value': [1, 0],
        })
        det_10 = detect_churn_target(df_one_zero, telco_profile)
        assert det_10['status'] == 'detected' and det_10['recommended_target'] == 'Churn Value'
        assert det_10['positive_values'] == [1] and det_10['negative_values'] == [0]

        df_ambig = pd.DataFrame({
            'CustomerID': ['C1', 'C2'],
            'Churn Label': ['Yes', 'No'],
            'Churn Value': [1, 0],
        })
        det_ambig = detect_churn_target(df_ambig, telco_profile)
        assert det_ambig['status'] == 'ambiguous' and len(det_ambig['candidates']) == 2

        df_no_target = pd.DataFrame({
            'CustomerID': ['C1', 'C2'],
            'Payment Method': ['Electronic check', 'Mailed check'],
            'Gender': ['Female', 'Male'],
            'Contract': ['Month-to-month', 'Two year'],
        })
        det_none = detect_churn_target(df_no_target, telco_profile)
        assert det_none['status'] == 'none' and det_none['recommended_target'] is None
        print("1. Telco Yes/No, 1/0, ambiguous & Payment Method exclusion: PASS")

        # 2. All 4 industries target detection & feature analysis
        for ind_id, target_col in [
            ('telco', 'Churn Label'),
            ('ride_hailing', 'churned'),
            ('ecommerce', 'churned'),
            ('subscription', 'churned'),
        ]:
            prof = get_industry_profile(ind_id)
            df_ind = pd.DataFrame({
                'customer_id': ['1', '2', '3', '4'],
                'metric_a': [10, 20, 30, 40],
                'constant_col': [1, 1, 1, 1],
                target_col: ['Yes', 'No', 'Yes', 'No'] if ind_id == 'telco' else [1, 0, 1, 0],
            })
            det = detect_churn_target(df_ind, prof)
            assert det['recommended_target'] == target_col, f"{ind_id} failed: {det}"
            feat = analyze_feature_candidates(df_ind, target_column=target_col, industry_profile=prof)
            excl_names = {e['name'] for e in feat['excluded_columns']}
            assert 'customer_id' in excl_names and target_col in excl_names and 'constant_col' in excl_names
            assert [f['name'] for f in feat['available_features']] == ['metric_a']
        print("2. All 4 industries target detection & automatic exclusions: PASS")

        # 3. Full E2E API test: Register -> Upload -> Mapping -> Churn Config -> Feature Selection -> Train -> Predict
        client = flask_app.app.test_client()
        csrf = client.get('/auth/csrf-token').get_json()['csrf_token']
        reg = client.post(
            '/auth/register-company',
            headers={'X-CSRF-Token': csrf},
            json={
                'company_name': f'Phase5 Org {tag}',
                'full_name': 'Phase5 Admin',
                'email': f'p5_{tag}@example.com',
                'password': 'AdminPassword123',
                'confirm_password': 'AdminPassword123',
            },
        )
        assert reg.status_code == 201, reg.get_json()
        user_id = reg.get_json()['user']['user_id']
        org_id = reg.get_json()['user']['organization']['org_id']
        csrf = reg.get_json()['csrf_token']

        ec_rows = [
            {
                'shopper_id': f'P5_{i}',
                'days_since_last_order': 90 if i % 4 == 0 else 6,
                'total_orders': 2 if i % 4 == 0 else 15,
                'order_frequency': 0.4 if i % 4 == 0 else 3.2,
                'total_spend': 1200.0 + i * 25,
                'avg_order_value': 110.0 + (i % 5) * 15,
                'customer_tenure_days': 150 + i * 3,
                'support_tickets': 4 if i % 4 == 0 else 0,
                'churned': 1 if i % 4 == 0 else 0,
            }
            for i in range(40)
        ]
        buf = io.BytesIO(pd.DataFrame(ec_rows).to_csv(index=False).encode('utf-8'))
        up = client.post(
            '/datasets/upload',
            headers={'X-CSRF-Token': csrf},
            data={'industry': 'ecommerce', 'file': (buf, f'p5_{tag}.csv')},
            content_type='multipart/form-data',
        )
        assert up.status_code in (200, 201), up.get_json()
        up_data = up.get_json()
        assert up_data['target_detection']['status'] == 'detected'
        assert up_data['target_detection']['recommended_target'] == 'churned'
        ds_id = up_data['dataset_id']
        created_ds_ids.append(ds_id)

        mapping = up_data['mapping_suggestion']['suggested_mapping']
        assert client.post(
            f'/datasets/{ds_id}/mapping',
            headers={'X-CSRF-Token': csrf},
            json={'column_mapping': mapping},
        ).status_code == 200

        assert client.post(
            f'/datasets/{ds_id}/churn-config',
            headers={'X-CSRF-Token': csrf},
            json={'mode': 'explicit', 'target_column': 'churned', 'positive_values': [1], 'negative_values': [0]},
        ).status_code == 200

        # Reject selecting target column as feature
        bad_feat = client.post(
            f'/datasets/{ds_id}/features',
            headers={'X-CSRF-Token': csrf},
            json={'selected_features': ['churned', 'total_orders']},
        )
        assert bad_feat.status_code == 400, bad_feat.get_json()

        # Deselect optional 'support_tickets' and confirm remaining core features
        selected_subset = [
            'days_since_last_order',
            'total_orders',
            'order_frequency',
            'total_spend',
            'avg_order_value',
            'customer_tenure_days',
        ]
        ok_feat = client.post(
            f'/datasets/{ds_id}/features',
            headers={'X-CSRF-Token': csrf},
            json={'selected_features': selected_subset},
        )
        assert ok_feat.status_code == 200 and ok_feat.get_json()['selected_features'] == selected_subset

        tr = client.post(
            f'/datasets/{ds_id}/train',
            headers={'X-CSRF-Token': csrf},
            json={'selection_metric': 'roc_auc'},
        )
        assert tr.status_code == 200, tr.get_json()

        bundle = load_model_artifact('ecommerce', ds_id, organization_id=org_id)
        assert bundle['selected_raw_features'] == selected_subset
        assert 'support_tickets' not in bundle['expected_raw_features']

        pred = client.post(
            f'/datasets/{ds_id}/predict',
            headers={'X-CSRF-Token': csrf},
            json={
                'days_since_last_order': 85,
                'total_orders': 2,
                'order_frequency': 0.5,
                'total_spend': 500.0,
                'avg_order_value': 100.0,
                'customer_tenure_days': 120,
            },
        )
        assert pred.status_code == 200, pred.get_json()
        print("3. Feature selection, leakage guard, training & prediction with selected subset: PASS")
    finally:
        db = get_database()
        if user_id:
            db['users'].delete_one({'user_id': user_id})
        if org_id:
            db['organizations'].delete_one({'org_id': org_id})
        if created_ds_ids:
            db['datasets'].delete_many({'dataset_id': {'$in': created_ds_ids}})
        for ds_id in created_ds_ids:
            for sub in ('uploads', os.path.join('models', 'ecommerce')):
                p = os.path.join(ARTIFACTS_ROOT, sub, ds_id)
                if os.path.exists(p):
                    shutil.rmtree(p, ignore_errors=True)
        print("Cleanup: Removed synthetic Phase 5 records and artifacts.")


if __name__ == '__main__':
    run_tests()
