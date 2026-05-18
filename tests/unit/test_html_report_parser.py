from collector.html_report_parser import HtmlReportParser


def test_html_report_parser_extracts_summary_and_failed_step() -> None:
    html = """
    <html><body>
      <section class="summary"><span>Passed</span><strong>2</strong></section>
      <section class="summary"><span>Failed</span><strong>1</strong></section>
      <section class="summary"><span>Skipped</span><strong>1</strong></section>
      <div class="test failed">
        <h3>Login with invalid password</h3>
        <div class="failed">Then login fails: AssertionError expected banner</div>
      </div>
    </body></html>
    """
    report = HtmlReportParser().parse(html)
    assert report.passed_count == 0
    assert report.failed_count == 1
    assert report.skipped_count == 0
    assert report.total_tests == 1
    assert report.test_results[0].failed_step == "Then login fails: AssertionError expected banner"


def test_html_report_parser_counts_from_tests_when_summary_missing() -> None:
    html = """
    <html><body>
      <div class="test"><h3>A</h3><span>Passed</span></div>
      <div class="test"><h3>B</h3><span>Failed</span></div>
      <div class="test"><h3>C</h3><span>Skipped</span></div>
    </body></html>
    """
    report = HtmlReportParser().parse(html)
    assert report.passed_count == 1
    assert report.failed_count == 1
    assert report.skipped_count == 1
