"""Additional practice contexts. IDs are persisted, independent of the original wording cycle."""

PRACTICE_BANKS = {
    100: {
        "addition": (
            "A depot had {a} crates. A truck delivered {b} more. How many crates are there now?",
            "गोदाम में {a} पेटियाँ थीं। ट्रक से {b} और आईं। अब कुल कितनी पेटियाँ हैं?",
            "Godown mein {a} crates the. Truck se {b} aur aaye. Ab total kitne crates hain?",
        ),
        "inventory": (
            "A depot had {a} crates. A truck collected {b} of them. How many crates are left?",
            "गोदाम में {a} पेटियाँ थीं। ट्रक {b} पेटियाँ ले गया। अब कितनी पेटियाँ बचीं?",
            "Godown mein {a} crates the. Truck {b} le gaya. Ab kitne crates bache?",
        ),
        "multiplication": (
            "A depot has {a} shelves with {b} crates on each shelf. How many crates does it hold?",
            "गोदाम में {a} शेल्फ़ हैं। हर शेल्फ़ पर {b} पेटियाँ हैं। कुल कितनी पेटियाँ हैं?",
            "Godown mein {a} shelves hain. Har shelf par {b} crates hain. Total crates kitne hain?",
        ),
        "geometry": (
            "A rectangular storage space has length {a} m and width {b} m. Calculate its area in square metres.",
            "एक आयताकार गोदाम की लंबाई {a} मीटर और चौड़ाई {b} मीटर है। उसका क्षेत्रफल वर्ग मीटर में निकालें।",
            "Ek rectangular godown ki length {a} m aur width {b} m hai. Area square metres mein batao.",
        ),
        "motion": (
            "A delivery drone flies at {a} m/s. After {b} seconds, what distance in metres has it travelled?",
            "एक ड्रोन {a} मीटर प्रति सेकंड की चाल से उड़ता है। {b} सेकंड में कितने मीटर की दूरी तय होगी?",
            "Drone ki speed {a} m/s hai. {b} seconds ke baad kitne metre ki doori tay hui?",
        ),
        "algebra": (
            "A depot received {a} equal shipments and {b} loose crates, for a total of {c} crates. How many crates per shipment?",
            "गोदाम में {a} बराबर खेप और {b} अलग पेटियाँ आईं। कुल {c} पेटियाँ हैं। हर खेप में कितनी पेटियाँ थीं?",
            "Godown ko {a} barabar shipments aur {b} alag crates mile. Total {c} crates hain. Har shipment mein kitne the?",
        ),
    },
    101: {
        "addition": (
            "The first concert sold {b} tickets and the second sold {a}. How many tickets were sold altogether?",
            "पहले कार्यक्रम के {b} टिकट और दूसरे के {a} टिकट बिके। दोनों में कुल कितने टिकट बिके?",
            "Pehle show ke {b} tickets bike aur doosre ke {a}. Dono shows mein total kitne tickets bike?",
        ),
        "inventory": (
            "A concert has {a} tickets on sale. If {b} are already sold, how many tickets remain available?",
            "कार्यक्रम के {a} टिकटों में से {b} बिक चुके हैं। अब कितने टिकट उपलब्ध हैं?",
            "Show ke {a} tickets mein se {b} bik chuke hain. Ab kitne tickets available hain?",
        ),
        "multiplication": (
            "A festival runs for {b} days. There are {a} performances per day. How many performances in all?",
            "उत्सव {b} दिन चलता है। प्रतिदिन {a} प्रस्तुतियाँ होती हैं। कुल कितनी प्रस्तुतियाँ होंगी?",
            "Festival {b} din chalega. Roz {a} performances hain. Total kitni performances hongi?",
        ),
        "geometry": (
            "A rectangular screen is {b} cm wide by {a} cm high. Find the display area in square centimetres.",
            "आयताकार स्क्रीन {b} सेमी चौड़ी और {a} सेमी ऊँची है। उसका क्षेत्रफल वर्ग सेमी में निकालें।",
            "Rectangular screen ki width {b} cm aur height {a} cm hai. Display ka area square cm mein kya hai?",
        ),
        "motion": (
            "For {b} seconds, a camera moves steadily at {a} millimetres per second. How far does it move in millimetres?",
            "कैमरा {b} सेकंड तक {a} मिलीमीटर प्रति सेकंड की गति से चलता है। वह कितने मिलीमीटर चला?",
            "Camera {b} seconds tak {a} mm per second se chalta hai. Kitne mm ka distance cover hua?",
        ),
        "algebra": (
            "A booking costs {c} in total. Each ticket costs {a} and the whole booking has one fee of {b}. How many tickets were booked?",
            "कुल भुगतान {c} रुपये है। एक टिकट का दाम {a} रुपये है और पूरी बुकिंग का शुल्क {b} रुपये है। कितने टिकट लिए गए?",
            "Total bill {c} hai. Har ticket ka rate {a} hai aur poori booking ki fee {b} hai. Kitne tickets book hue?",
        ),
    },
}
