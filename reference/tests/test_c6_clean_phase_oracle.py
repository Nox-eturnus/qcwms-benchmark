"""C6 contract, adversarial executable, native quantum and artifact tests."""
import copy
import unittest
from unittest.mock import patch

from scripts import c6_clean_phase_oracle as c6
from scripts import validate_c6_oracle as v


def tiny():
    return dict(image=[[0, 1, 0], [1, 1, 0]], bit_depth=1, j_max=2,
                lambda_rational=[1, 8], weight_family='UNIFORM',
                coverage_rational=[1, 2], sign_policy='OFF', fine_floor='OFF',
                policy='CACHE_INTENSITIES', ablation='FULL_CHAIN')


class C6Tests(unittest.TestCase):
    def test_native_operator_and_statevector_all_basis_and_complex(self):
        import numpy as np
        from qiskit import QuantumCircuit
        from qiskit.quantum_info import Operator, Statevector
        # Reversible toy U writes x0 XOR (x0 AND x1) into mark q2.
        # Dense evidence is explicitly for the wrapper, not an image oracle.
        u = QuantumCircuit(3)
        u.cx(0, 2)
        u.ccx(0, 1, 2)
        b = c6.kickback_circuit(u, 2)
        qc = b['circuit']
        actual = Operator(qc).data
        expected = np.zeros((16, 16), complex)
        for x in range(16):
            mark = ((x >> 2) & 1) ^ (x & 1) ^ ((x & 1) & ((x >> 1) & 1))
            expected[x ^ (mark << 3), x] = 1
        np.testing.assert_allclose(actual, expected, atol=1e-12, rtol=0)
        np.testing.assert_allclose(actual @ actual, np.eye(16), atol=1e-12, rtol=0)
        pg = b['primitive_program']
        observed, _ = c6.c5.execute_lanes(pg, 4, list(range(16)))
        self.assertEqual(observed, list(np.argmax(abs(expected), axis=0)))
        state = np.zeros(16, complex)
        wanted = np.zeros(16, complex)
        for x in range(4):
            a = complex(x+1, (-1)**x)
            mark = (x & 1) ^ ((x & 1) & ((x >> 1) & 1))
            state[x], state[x+8] = a, -a
            wanted[x], wanted[x+8] = (-1)**mark*a, -(-1)**mark*a
        norm = np.linalg.norm(state)
        evolved = Statevector(state/norm).evolve(qc)
        np.testing.assert_allclose(evolved.data, wanted/norm, atol=1e-12, rtol=0)
        np.testing.assert_allclose(evolved.evolve(qc).data, state/norm, atol=1e-12, rtol=0)

    def test_padded_full_coherent_work_and_involution(self):
        r = v.case_record('tiny', tiny())
        self.assertEqual(len(r['points']), 8)
        self.assertEqual(r['invalid_addresses'], 2)
        self.assertGreater(r['marked_addresses'], 0)
        self.assertLess(r['marked_addresses'], 8)
        self.assertEqual(r['dynamic_workspace']['final_nonzero_workspace_wires'], 0)
        self.assertTrue(all(x['observed'] == x['expected'] for x in r['coherent_state']))

    def test_every_policy_and_ablation(self):
        for policy in c6.c5.c3.POLICIES:
            for ablation in v.old.ABLATIONS:
                with self.subTest(policy=policy, ablation=ablation):
                    v.case_record('ablation', tiny() | dict(policy=policy, ablation=ablation))

    def test_sign_floor_and_weights(self):
        for sign in ('OFF', 'ANCHOR_FINE'):
            for floor in ('OFF', 'ON_AT_PRIMARY_THRESHOLD'):
                v.case_record('policy', tiny() | dict(sign_policy=sign, fine_floor=floor,
                                                     weight_family='COARSE_LINEAR'))

    def test_zero_and_wide_chunked_input(self):
        zero = v.case_record('zero', tiny() | dict(image=[[0]], j_max=1))
        self.assertEqual(zero['marked_addresses'], 0)
        self.assertEqual(zero['invalid_addresses'], 3)
        wide = v.case_record('wide', tiny() | dict(image=[[0, (1 << 40)-1]], bit_depth=40, j_max=4))
        self.assertEqual(wide['resources']['original_pixel_chunks_per_query'], 2)

    def test_full_resource_multiplicity(self):
        b = c6.build_phase_oracle(**tiny())
        r = b['resources']
        self.assertEqual(r['primitive_gates'], 2*r['c5_resources']['primitive_gates']+1)
        self.assertEqual(r['query_calls'], 2*r['c5_resources']['query_calls'])
        self.assertEqual(r['c5_forward_queries'], r['c5_inverse_queries'])
        self.assertEqual(r['allocated_work_qubits']+r['address_qubits']+1, r['num_qubits'])
        self.assertLessEqual(r['num_qubits'], r['conservative_qubit_bound'])
        self.assertLessEqual(r['primitive_gates'], r['conservative_gate_bound'])

    def test_preallocation_and_strict_argument_guards(self):
        for key in c6.c5.DEFAULT_BUDGET:
            if key == 'max_samples':
                continue
            with self.subTest(key=key), patch('qiskit.QuantumRegister', side_effect=AssertionError('allocated')):
                with self.assertRaises(ValueError):
                    c6.build_phase_oracle(**tiny(), budget=c6.c5.DEFAULT_BUDGET | {key: 1})
        for key, value in (('bit_depth', True), ('j_max', 0), ('lambda_rational', [1, 0]),
                           ('policy', 'invented'), ('ablation', 'invented')):
            with self.assertRaises((ValueError, TypeError)):
                c6.build_phase_oracle(**(tiny() | {key: value}))

    def test_fresh_executable_not_cached_program(self):
        b = c6.build_phase_oracle(**tiny())
        inputs = [c6.input_basis(b, 0, 0)]
        positive, _ = c6.execute_basis(b, inputs)
        b['circuit'].x(b['register_indices']['workspace'][0])
        changed, dynamic = c6.execute_basis(b, inputs)
        self.assertNotEqual(positive, changed)
        self.assertEqual(dynamic['final_nonzero_workspace_wires'], 1)

    def test_changed_mark_and_dirty_work_rejected(self):
        positive = v.case_record('control', tiny())
        self.assertGreater(positive['marked_addresses'], 0)
        real = c6.build_phase_oracle
        for which in ('phase', 'work', 'missing_kickback'):
            def corrupt(**args):
                b = real(**args)
                if which == 'missing_kickback':
                    middle = len(b['circuit'].data)//2
                    self.assertEqual(b['circuit'].data[middle].operation.name, 'cx')
                    del b['circuit'].data[middle]
                else:
                    target = b['phase_index'] if which == 'phase' else b['register_indices']['workspace'][0]
                    b['circuit'].x(target)
                # Recompute cache to reach the semantic check, not merely cache mismatch.
                b['primitive_program'], b['query_spans'] = c6.c2.compile_permutation_program_with_spans(b['circuit'], b['budget'])
                return b
            with patch.object(c6, 'build_phase_oracle', side_effect=corrupt):
                with self.assertRaisesRegex(ValueError, 'mark/cleanup mismatch'):
                    v.case_record('mutated', tiny())

    def test_nonunitary_and_phase_metadata_rejected(self):
        from qiskit import QuantumCircuit
        from qiskit.circuit import Parameter
        for phase in (0.25, float('nan'), float('inf'), Parameter('phi')):
            u = QuantumCircuit(2)
            u.cx(0, 1)
            u.global_phase = phase
            with self.assertRaises((ValueError, TypeError)):
                c6.kickback_circuit(u, 1)
        u = QuantumCircuit(2)
        u.reset(1)
        with self.assertRaises((ValueError, TypeError)):
            c6.kickback_circuit(u, 1)
        u = QuantumCircuit(2, 1)
        u.measure(0, 0)
        with self.assertRaises((ValueError, TypeError)):
            c6.kickback_circuit(u, 1)

    def test_encoded_inputs_and_sample_guard(self):
        b = c6.build_phase_oracle(**tiny())
        for r, c, p in ((True, 0, 0), (2, 0, 0), (0, 4, 0), (0, 0, 2)):
            with self.assertRaises(ValueError):
                c6.input_basis(b, r, c, p)
        b['budget'] = b['budget'] | dict(max_samples=1)
        with self.assertRaisesRegex(ValueError, 'lane budget'):
            c6.execute_basis(b, [0, 1])


class ArtifactTests(unittest.TestCase):
    def test_stored_pair_and_byte_hygiene(self):
        for name in (*v.SOURCES[:3], str(v.JSON_PATH), str(v.MARKDOWN_PATH)):
            data = (v.ROOT/name).read_bytes()
            data.decode('utf-8')
            self.assertNotIn(b'\r', data)
            self.assertFalse(data.startswith(b'\xef\xbb\xbf'))
            self.assertTrue(data.endswith(b'\n') and not data.endswith(b'\n\n'))
        v.validate_pair((v.ROOT/v.JSON_PATH).read_bytes(), (v.ROOT/v.MARKDOWN_PATH).read_bytes())

    def test_forged_binding_and_markdown_rejected(self):
        data, md = (v.ROOT/v.JSON_PATH).read_bytes(), (v.ROOT/v.MARKDOWN_PATH).read_bytes()
        record = v.validate_pair(data, md)
        forged = copy.deepcopy(record)
        key = next(iter(forged['source_hashes']))
        forged['source_hashes'][key] = '0'*64
        self.assertNotEqual(v.encoded(forged), data)
        with self.assertRaisesRegex(ValueError, 'source bindings'):
            v.validate_pair(v.encoded(forged), v.render(forged).encode())
        with self.assertRaisesRegex(ValueError, 'Markdown'):
            v.validate_pair(data, md+b'changed\n')

    def test_corpus_contains_frozen_and_exhaustive_scope(self):
        records = dict(v.declarations(v.authority()))
        self.assertEqual(sum(k.startswith('BINARY_2X2') for k in records), 16)
        self.assertIn('ACCEPTED_A7_OPERATING_POINT', records)
        self.assertIn('B40_J4_CHUNKED', records)
        for name in ('F16_RECTANGLE_BASE', 'ZERO_SINGLETON'):
            self.assertIn(name, records)


if __name__ == '__main__':
    unittest.main()
