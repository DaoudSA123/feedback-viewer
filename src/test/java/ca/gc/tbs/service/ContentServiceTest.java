package ca.gc.tbs.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import ca.gc.tbs.service.ContentService.NameSpan;
import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class ContentServiceTest {

  private BadWords badWords;
  private ContentService contentService;

  @BeforeEach
  void setUp() {
    badWords = mock(BadWords.class);
    when(badWords.getAllowedWords()).thenReturn(Set.of());
    // Small cleanup index: teacher, enseignant, quebec, and the phrase "prince edward island"
    CleanupWords cleanupWords = new CleanupWords("/cleanup-test/");
    cleanupWords.init();
    contentService = new ContentService(badWords, cleanupWords);
    contentService.init();
  }

  @Test
  void redactsEveryOccurrenceOfARepeatedName() {
    String cleaned =
        contentService.cleanNames("John Smith called me. Later John Smith called again.");

    assertThat(cleaned).doesNotContain("John").doesNotContain("Smith");
  }

  @Test
  void redactsDistinctNamesAndKeepsTheRestOfTheText() {
    String content = "I spoke with John Smith and then with Mary Johnson about my file.";

    String cleaned = contentService.cleanNames(content);

    assertThat(cleaned)
        .isEqualTo("I spoke with ########## and then with ############ about my file.")
        .hasSameSizeAs(content);
  }

  @Test
  void leavesContentWithoutNamesUnchanged() {
    String content = "The page did not load when I tried to apply.";

    assertThat(contentService.cleanNames(content)).isEqualTo(content);
  }

  @Test
  void peelHashesARepeatedNameAtBothSpans() {
    String content = "John Smith called me. Later John Smith called again.";

    String cleaned =
        contentService.cleanNames(content, List.of(new NameSpan(0, 10), new NameSpan(28, 38)));

    assertThat(cleaned).isEqualTo("########## called me. Later ########## called again.");
  }

  @Test
  void peelLeavesASpanOfOnlyCleanupWordsVisible() {
    String content = "Ask Teacher Enseignant today.";

    assertThat(contentService.cleanNames(content, List.of(new NameSpan(4, 22)))).isEqualTo(content);
  }

  @Test
  void peelKeepsACleanupWordInTheMiddleOfASpan() {
    String content = "John teacher Smith said hi.";

    assertThat(contentService.cleanNames(content, List.of(new NameSpan(0, 18))))
        .isEqualTo("#### teacher ##### said hi.");
  }

  @Test
  void peelKeepsAPhraseInsideALongerSpan() {
    String content = "I met Prince Edward Island Sarah there.";

    assertThat(contentService.cleanNames(content, List.of(new NameSpan(6, 32))))
        .isEqualTo("I met Prince Edward Island ##### there.");
  }

  @Test
  void peelHashesAPhraseTokenThatIsTheWholeSpan() {
    String content = "Edward called.";

    assertThat(contentService.cleanNames(content, List.of(new NameSpan(0, 6))))
        .isEqualTo("###### called.");
  }

  @Test
  void peelLeavesContentWithNoSpansUnchanged() {
    String content = "John Smith called me.";

    assertThat(contentService.cleanNames(content, List.of())).isEqualTo(content);
  }

  @Test
  void peelKeepsAnAllowedWordThatIsNotInTheCleanupIndex() {
    when(badWords.getAllowedWords()).thenReturn(Set.of("teacher"));
    var service = new ContentService(badWords, new CleanupWords());

    assertThat(service.cleanNames("John teacher Smith said hi.", List.of(new NameSpan(0, 18))))
        .isEqualTo("#### teacher ##### said hi.");
  }

  @Test
  void peelDoesNotPeelATokenOutOfAMultiWordAllowedEntry() {
    when(badWords.getAllowedWords()).thenReturn(Set.of("mary anne"));

    assertThat(contentService.cleanNames("Mary Anne Smith called.", List.of(new NameSpan(0, 15))))
        .isEqualTo("############### called.");
  }

  @Test
  void peelKeepsWordsOfThreeLettersOrLess() {
    String content = "Mary Ann Li Smith called.";

    assertThat(contentService.cleanNames(content, List.of(new NameSpan(0, 17))))
        .isEqualTo("#### Ann Li ##### called.");
  }

  @Test
  void peelIgnoresPunctuationWhenCountingLetters() {
    String content = "Smith, Al. called.";

    assertThat(contentService.cleanNames(content, List.of(new NameSpan(0, 10))))
        .isEqualTo("###### Al. called.");
  }

  @Test
  void peelCleanupMatchIgnoresCaseAndAccents() {
    String content = "TEACHER Teacher Québec Smith";

    assertThat(contentService.cleanNames(content, List.of(new NameSpan(0, 28))))
        .isEqualTo("TEACHER Teacher Québec #####");
  }

  @Test
  void peelAllowedMatchIgnoresCaseButNotAccents() {
    when(badWords.getAllowedWords()).thenReturn(Set.of("josé", "rene"));

    assertThat(contentService.cleanNames("JOSÉ René Smith", List.of(new NameSpan(0, 15))))
        .isEqualTo("JOSÉ ##########");
  }
}
