from swebench.harness.log_parsers.c import parse_log_doctest


def test_doctest_unhandled_exceptions_fail_the_containing_subcases():
    # With -s -r=xml, an expected throw belongs to a passing Expression.
    # An exception escaping a SUBCASE is a direct child of that SubCase.
    log = """
    <doctest>
      <TestSuite>
        <TestCase name="arithmetic">
          <SubCase name="expected">
            <Expression success="true" type="CHECK_THROWS_AS">
              <Exception>expected</Exception>
            </Expression>
          </SubCase>
          <SubCase name="unexpected">
            <Expression success="true" type="CHECK"/>
            <Exception crash="false">unexpected</Exception>
          </SubCase>
        </TestCase>
        <TestCase name="deeper">
          <SubCase name="nested">
            <SubCase name="leaf">
              <Exception crash="false">unhandled</Exception>
            </SubCase>
          </SubCase>
        </TestCase>
      </TestSuite>
    </doctest>
    """
    assert parse_log_doctest(log, test_spec=None) == {
        "arithmetic > expected": "PASSED",
        "arithmetic > unexpected": "FAILED",
        "deeper > nested": "FAILED",
        "deeper > leaf": "FAILED",
    }
