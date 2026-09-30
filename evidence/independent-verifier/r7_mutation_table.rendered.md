<!-- 机器生成，请勿手改（渲染脚本与命令见 EVIDENCE 第 14.9.1 节）-->

`evidence/mutation-report.json` sha256 = `d038be07dd92d1a1459b2ccb0c11de3c5ff99d4e429dc43e33205092a78de289`

总数 **60**，杀死 **60**，存活 **[]**，编译失败 **0**

| 变异体 | 套件 | 场景 | 文件 | 判决 | 最先失败的用例（最多 2 个） |
|---|---|---|---|---|---|
| MUT-PY-1 | python | S14 | `pipeline/puma/app.py` | killed | `pipeline/tests/test_records_paging.py::test_records_slice_matches_the_full_filtered_list_exhaustively`、`pipeline/tests/test_records_paging.py::test_records_paged_walk_reconstructs_every_record_exactly_once` |
| MUT-PY-2 | python | S14 | `pipeline/puma/app.py` | killed | `pipeline/tests/test_records_paging.py::test_records_reject_out_of_range_paging_and_accept_the_exact_upper_bound` |
| MUT-PY-3 | python | S14 | `pipeline/puma/app.py` | killed | `pipeline/tests/test_records_paging.py::test_records_slice_matches_the_full_filtered_list_exhaustively`、`pipeline/tests/test_records_paging.py::test_records_paged_walk_reconstructs_every_record_exactly_once` |
| MUT-PY-5 | python | S14 | `pipeline/puma/app.py` | killed | `pipeline/tests/test_records_paging.py::test_records_accept_the_documented_splits_and_422_on_anything_else` |
| MUT-PY-4 | python | S14 | `pipeline/puma/app.py` | killed | `pipeline/tests/test_records_paging.py::test_records_reject_out_of_range_paging_and_accept_the_exact_upper_bound` |
| MUT-BE-1 | backend | S1 | `backend/src/main/java/org/puma/auth/AuthFilter.java` | killed | `AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial`、`AuthBoundaryAdversarialTest.everyServedPrivateRouteRejectsAnonymousCallers` |
| MUT-BE-2 | backend | S1 | `backend/src/main/java/org/puma/auth/AuthFilter.java` | killed | `AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial`、`AuthBoundaryAdversarialTest.everyServedPrivateRouteRejectsAnonymousCallers` |
| MUT-BE-3 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial`、`AuthDisabledModeTest.aPresentTokenIsStillVerifiedWhenAuthenticationIsOptional` |
| MUT-BE-4 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections`、`TokenServiceTest.rejectsTamperedExpiredAndForeignTokens` |
| MUT-BE-5 | backend | S4 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections`、`TokenServiceTest.policyChangeInvalidatesPreviouslyIssuedTokens` |
| MUT-BE-6 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections` |
| MUT-BE-7 | backend | S3 | `backend/src/main/java/org/puma/auth/EmailPolicy.java` | killed | `PumaApiIntegrationTest.tokenEndpointOnlyIssuesToStudentEducationMailboxes`、`EmailPolicyPropertyTest.acceptsOnlyLowercaseAsciiStudentMailboxesUnderEducationDomains` |
| MUT-BE-8 | backend | S3 | `backend/src/main/java/org/puma/auth/EmailPolicy.java` | killed | `EmailPolicyPropertyTest.acceptsOnlyLowercaseAsciiStudentMailboxesUnderEducationDomains`、`EmailPolicyPropertyTest.pinsBothDirectionsOfTheEligibilityRule` |
| MUT-BE-9 | backend | S3 | `backend/src/main/java/org/puma/auth/EmailPolicy.java` | killed | `EmailPolicyPropertyTest.rejectsAddressesThatExceedThePublishedLengthLimits` |
| MUT-BE-10 | backend | S9 | `backend/src/main/java/org/puma/api/JsonRequestLimitFilter.java` | killed | `PumaApiIntegrationTest.oversizedJsonBodiesAndUnsupportedMethodsHaveConsistentErrors` |
| MUT-BE-11 | backend | S6 | `backend/src/main/java/org/puma/questions/QuestionService.java` | killed | `PumaApiIntegrationTest.historyPagingBoundsMatchTheDocumentedLimits` |
| MUT-BE-12 | backend | S7 | `backend/src/main/java/org/puma/questions/QuestionService.java` | killed | `AuthDisabledModeTest.historyStaysScopedToTheMailboxThatOwnsIt`、`PumaApiIntegrationTest.aForeignRecordCannotBeReadOrDeletedAndItsContentNeverLeaks` |
| MUT-BE-15 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections` |
| MUT-BE-16 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections` |
| MUT-BE-17 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections` |
| MUT-BE-23 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections` |
| MUT-BE-24 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections` |
| MUT-BE-25 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify` |
| MUT-BE-26 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.everyMailboxThePolicyAcceptsRoundTripsThroughIssueAndVerify` |
| MUT-BE-18 | backend | S1 | `backend/src/main/java/org/puma/auth/AuthFilter.java` | killed | `EncodedPathAuthBypassTest.everyPrivateRouteRejectsAnonymousCallersEvenWhenThePathIsPercentEncoded`、`EncodedPathAuthBypassTest.normalisationAndEncodingVariantsCannotReachAPrivateHandler` |
| MUT-BE-22 | backend | S2 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenServicePropertyTest.enforcesExpiryAndIssuedAtBoundariesInBothDirections` |
| MUT-BE-19 | backend | S1 | `backend/src/main/java/org/puma/auth/AuthFilter.java` | killed | `EncodedPathAuthBypassTest.normalisationAndEncodingVariantsCannotReachAPrivateHandler` |
| MUT-BE-20 | backend | S1 | `backend/src/main/java/org/puma/auth/AuthFilter.java` | killed | `EncodedPathAuthBypassTest.normalisationAndEncodingVariantsCannotReachAPrivateHandler` |
| MUT-BE-21 | backend | S1 | `backend/src/main/java/org/puma/auth/AuthFilter.java` | killed | `AuthBoundaryAdversarialTest.errorEnvelopesAreBoundedAndNeverCarryTokenMaterial`、`AuthBoundaryAdversarialTest.everyServedPrivateRouteRejectsAnonymousCallers` |
| MUT-BE-14 | backend | S14 | `backend/src/main/java/org/puma/api/PumaController.java` | killed | `PumaApiIntegrationTest.datasetProxiesCountsAndRecordsAndValidatesFilters` |
| MUT-BE-13 | backend | S6 | `backend/src/main/java/org/puma/questions/QuestionService.java` | killed | `AuthDisabledModeTest.historyStaysScopedToTheMailboxThatOwnsIt`、`PumaApiIntegrationTest.historyIsPrivateToItsOwnerAndDeletable` |
| MUT-BE-27 | backend | S15 | `backend/src/main/java/org/puma/auth/RevocationStore.java` | killed | `TokenRevocationTest.identityInTheBodyIsIgnoredSoNobodyCanLogSomebodyElseOut`、`TokenRevocationTest.mailboxRevocationKeepsTheLedgerSoATokenIssuedInTheWindowStaysRevocable` |
| MUT-BE-28 | backend | S18 | `backend/src/main/java/org/puma/auth/RevocationStore.java` | killed | `TokenRevocationTest.mailboxRevocationKeepsTheLedgerSoATokenIssuedInTheWindowStaysRevocable`、`TokenRevocationTest.revocationIsIdempotentAndTheTableStaysBounded` |
| MUT-BE-29 | backend | S16 | `backend/src/main/java/org/puma/auth/RevocationStore.java` | killed | `TokenRevocationTest.identityInTheBodyIsIgnoredSoNobodyCanLogSomebodyElseOut`、`TokenRevocationTest.mailboxRevocationKeepsTheLedgerSoATokenIssuedInTheWindowStaysRevocable` |
| MUT-BE-30 | backend | S18 | `backend/src/main/java/org/puma/auth/RevocationStore.java` | killed | `TokenRevocationTest.revocationIsIdempotentAndTheTableStaysBounded` |
| MUT-BE-31 | backend | S19 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenRevocationTest.aTokenWithoutAnIdCannotBeRevokedAndIsThereforeRefused` |
| MUT-BE-42 | backend | S16 | `backend/src/main/java/org/puma/auth/TokenService.java` | killed | `TokenRevocationTest.identityInTheBodyIsIgnoredSoNobodyCanLogSomebodyElseOut`、`TokenRevocationTest.mailboxRevocationKeepsTheLedgerSoATokenIssuedInTheWindowStaysRevocable` |
| MUT-BE-32 | backend | S21 | `backend/src/main/java/org/puma/auth/ChallengeService.java` | killed | `MailboxOwnershipTest.attemptBudgetIsChargedPerChallenge`、`MailboxOwnershipTest.wrongCodesExhaustTheAttemptBudgetAndEvenTheRightCodeThenFails` |
| MUT-BE-33 | backend | S22 | `backend/src/main/java/org/puma/auth/ChallengeService.java` | killed | `MailboxOwnershipTest.theCodeFromTheMailboxUnlocksExactlyThatMailbox` |
| MUT-BE-34 | backend | S21 | `backend/src/main/java/org/puma/auth/ChallengeService.java` | killed | `MailboxOwnershipTest.attemptBudgetIsChargedPerChallenge`、`MailboxOwnershipTest.wrongCodesExhaustTheAttemptBudgetAndEvenTheRightCodeThenFails` |
| MUT-BE-35 | backend | S21 | `backend/src/main/java/org/puma/auth/ChallengeService.java` | killed | `MailboxOwnershipTest.issuingCodesIsRateLimitedPerMailbox` |
| MUT-BE-36 | backend | S24 | `backend/src/main/java/org/puma/auth/ChallengeService.java` | killed | `MailboxOwnershipDeliveryFailureTest.whenTheMailCannotBeSentTheChallengeFailsAndLeavesNoUsableCode` |
| MUT-BE-43 | backend | S20 | `backend/src/main/java/org/puma/auth/ChallengeService.java` | killed | `MailboxOwnershipTest.codesAreRandomEnoughThatTheyCannotBeAConstant`、`MailboxOwnershipTest.expiredCodesAreRejectedButAFreshOneStillWorks` |
| MUT-BE-37 | backend | S27 | `backend/src/main/java/org/puma/auth/SmtpMailSender.java` | killed | `SmtpMailSenderTest.startTlsIsRequiredWhenConfiguredAndNeverFallsBackToPlaintext`、`SmtpMailSenderTlsTest.aCertificateOutsideTheConfiguredTrustStoreIsRefused` |
| MUT-BE-38 | backend | S27 | `backend/src/main/java/org/puma/auth/SmtpMailSender.java` | killed | `SmtpMailSenderTlsTest.aTrustedCertificateForTheConnectedAddressIsAcceptedAndTheCodeIsDelivered`、`SmtpMailSenderTest.authenticatesWithBase64CredentialsWhenConfigured` |
| MUT-BE-39 | backend | S18 | `backend/src/main/java/org/puma/auth/AuthController.java` | killed | `TokenRevocationTest.rejectionsAndUnsupportedScopesAreBounded` |
| MUT-BE-40 | backend | S15 | `backend/src/main/java/org/puma/auth/AuthController.java` | killed | `AuthDisabledModeTest.revocationStillRequiresAnIdentityWhenAuthenticationIsOptional` |
| MUT-BE-41 | backend | S20 | `backend/src/main/java/org/puma/auth/AuthFilter.java` | killed | `ApiContractTest.documentedOperationsMatchServedRoutes`、`AuthBoundaryAdversarialTest.everyServedPrivateRouteRejectsAnonymousCallers` |
| MUT-SDK-1 | sdk | S11 | `sdk/java/src/main/java/org/puma/sdk/HttpTransport.java` | killed | `PumaClientAdversarialTest.aThrottledQuestionIsNeverSubmittedTwice` |
| MUT-SDK-2 | sdk | S12 | `sdk/java/src/main/java/org/puma/sdk/TokenManager.java` | killed | `TokenManagerConcurrencyTest.sixteenThreadsOnASharedClientFetchExactlyOneToken` |
| MUT-SDK-3 | sdk | S13 | `sdk/java/src/main/java/org/puma/sdk/MultipartBody.java` | killed | `PumaClientAdversarialTest.aHostileFileNameCannotInjectAMultipartHeaderOrPart` |
| MUT-SDK-4 | sdk | S13 | `sdk/java/src/main/java/org/puma/sdk/HttpTransport.java` | killed | `PumaClientAdversarialTest.aPersistentlyRejectedTokenStopsAfterABoundedNumberOfAttempts` |
| MUT-SDK-5 | sdk | S13 | `sdk/java/src/main/java/org/puma/sdk/PumaClient.java` | killed | `PumaClientAdversarialTest.validJsonWithTheWrongShapeBecomesATransportFailureNotARawJacksonError` |
| MUT-SDK-7 | sdk | S11 | `sdk/java/src/main/java/org/puma/sdk/HttpTransport.java` | killed | `PumaClientAdversarialTest.aThrottledQuestionIsNeverSubmittedTwice` |
| MUT-SDK-6 | sdk | S13 | `sdk/java/src/main/java/org/puma/sdk/HttpTransport.java` | killed | `PumaClientAdversarialTest.untrustedUpstreamTextIsBoundedInExceptionMessages` |
| MUT-SDK-8 | sdk | S20 | `sdk/java/src/main/java/org/puma/sdk/HttpTransport.java` | killed | `PumaClientTest.challengeIsAnonymousEvenWhenTheClientHoldsCredentials` |
| MUT-SDK-9 | sdk | S15 | `sdk/java/src/main/java/org/puma/sdk/PumaClient.java` | killed | `PumaClientTest.mailboxRevokeForgetsTheSpentOneTimeCode`、`PumaClientTest.revokeDropsTheCachedTokenSoTheNextCallReauthenticates` |
| MUT-SDK-10 | sdk | S22 | `sdk/java/src/main/java/org/puma/sdk/PumaClient.java` | killed | `PumaClientTest.mailboxRevokeForgetsTheSpentOneTimeCode` |
| MUT-BE-59 | backend | S25 | `backend/src/main/java/org/puma/auth/AuthConfigReport.java` | killed | `AuthConfigReportTest.configurationFileSpellingIsRecognisedToo`、`AuthConfigReportTest.effectiveConfigurationListsBoundValuesAndMasksCredentials` |
| MUT-BE-60 | backend | S25 | `backend/src/main/java/org/puma/auth/AuthConfigReport.java` | killed | `AuthConfigReportTest.misspelledKeyAppearsInTheDeclaredLineWhileTheEffectiveValueStaysDefault` |
