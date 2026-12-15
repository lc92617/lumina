import unittest
from unittest.mock import patch

from app.services import vsignals_techmaster_service as service


class TechMasterTests(unittest.TestCase):
    def test_sse_packets_and_final_unterminated_packet(self):
        lines = [b'event: report_chunk\n', b'data: {"type":"report_chunk",\n',
                 b'data: "payload":{"chunk":"text"}}\n', b'\n',
                 b'data: {"type":"report_done","payload":{}}']
        events = list(service.iter_events(lines))
        self.assertEqual([e['type'] for e in events], ['report_chunk', 'report_done'])

    def test_original_core_is_preserved(self):
        report = '<core>**原始研判**，不作改写。</core>\n其他报告正文\n__ADVISOR_SUMMARY_START__{"direction":"中性"}__ADVISOR_SUMMARY_END__'
        self.assertEqual(service.extract_conclusion(report), '**原始研判**，不作改写。')

    def test_empty_and_plain_reports(self):
        self.assertEqual(service.extract_conclusion(''), '')
        self.assertEqual(service.extract_conclusion('原始报告'), '原始报告')

    def test_same_symbol_and_period_share_stream(self):
        with patch.object(service, '_jobs', {}), patch.object(service._pool, 'submit') as submit:
            first = service._job('688002.sh', 'day')
            self.assertIs(first, service._job('688002.SH', 'day'))
            self.assertEqual(submit.call_count, 1)
            first.done.set()
            self.assertIsNot(first, service._job('688002.SH', 'day', refresh=True))

    def test_period_validation(self):
        with self.assertRaises(ValueError):
            service._job('688002.SH', 'invalid')

    def test_core_returns_before_full_report_finishes(self):
        job = service.AnalysisJob(report='<core>原始核心研判</core>后续报告尚在生成')
        job.core_ready.set()
        with patch.object(service, '_job', return_value=job):
            self.assertEqual(service.get_conclusion('600436.SH'), '原始核心研判')
        self.assertFalse(job.done.is_set())

    def test_late_report_error_does_not_discard_complete_core(self):
        job = service.AnalysisJob(report='<core>完整核心研判</core>', error='后续报告超时')
        job.core_ready.set()
        with patch.object(service, '_job', return_value=job):
            self.assertEqual(service.get_conclusion('600436.SH'), '完整核心研判')


if __name__ == '__main__':
    unittest.main()
