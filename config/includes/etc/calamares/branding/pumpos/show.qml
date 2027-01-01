import QtQuick 2.15
import calamares.slideshow 1.0

Presentation {
    id: deck
    Rectangle { anchors.fill: parent; color: "#0e0f11"; z: -1 }
    Timer { interval: 9000; running: deck.activatedInCalamares; repeat: true; onTriggered: deck.goToNextSlide() }
    Slide { anchors.fill: parent; Image { source: "slide1.png"; anchors.centerIn: parent; width: Math.min(parent.width - 40, 900); fillMode: Image.PreserveAspectFit } }
    Slide { anchors.fill: parent; Image { source: "slide2.png"; anchors.centerIn: parent; width: Math.min(parent.width - 40, 900); fillMode: Image.PreserveAspectFit } }
    Slide { anchors.fill: parent; Image { source: "slide3.png"; anchors.centerIn: parent; width: Math.min(parent.width - 40, 900); fillMode: Image.PreserveAspectFit } }
    function onActivate() { deck.currentSlide = 0 }
    function onLeave() {}
}
